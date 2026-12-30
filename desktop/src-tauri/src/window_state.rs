//! Window position, size and maximized state between runs, kept in <data>\window-state.json by the official
//! tauri-plugin-window-state. This module covers what the plugin leaves out:
//! - a window saved on a monitor that is gone opens centred on the primary one (the plugin lets Windows choose);
//! - a window closed while maximized (or minimized) keeps its normal position: the plugin guesses it from the last
//!   two moves, which is wrong from the second maximized run on.

use std::fs;
use std::path::{Path, PathBuf};
use std::sync::Mutex;

use serde_json::Value;
use tauri::plugin::TauriPlugin;
use tauri::{Monitor, PhysicalPosition, PhysicalSize, WebviewWindow, Wry};
use tauri_plugin_window_state::{Builder, StateFlags};
use windows::Win32::UI::WindowsAndMessaging::{
    GetWindowPlacement, SW_SHOWMAXIMIZED, SW_SHOWMINIMIZED, WINDOWPLACEMENT, WPF_RESTORETOMAXIMIZED,
};

const LABEL: &str = "main";
/// Part of the title bar that must be on a monitor for the window to be reachable with the mouse.
const REACHABLE_WIDTH: i32 = 100;
const TITLE_BAR_HEIGHT: i32 = 30;

/// Normal position and maximized state read from Windows when the window closes.
struct Closed {
    position: PhysicalPosition<i32>,
    maximized: bool,
}

pub struct WindowStateFile {
    path: PathBuf,
    closed: Mutex<Option<Closed>>,
}

impl WindowStateFile {
    pub fn new(data_dir: &Path) -> Self {
        Self { path: data_dir.join("window-state.json"), closed: Mutex::new(None) }
    }

    /// The plugin. It restores the window as soon as it is built, still hidden. Visibility is not its business: the
    /// window shows itself once the loading page has painted.
    pub fn plugin(&self) -> TauriPlugin<Wry> {
        // an absolute file name replaces the plugin's own folder: the state stays with the rest of the app's data
        Builder::new()
            .with_filename(self.path.to_string_lossy())
            .with_state_flags(StateFlags::POSITION | StateFlags::SIZE | StateFlags::MAXIMIZED)
            .build()
    }

    fn read(&self) -> Option<Value> {
        serde_json::from_slice(&fs::read(&self.path).ok()?).ok()
    }

    /// Finishes the restore of a window that was just built (still hidden). First run: maximized.
    pub fn settle(&self, window: &WebviewWindow) -> tauri::Result<()> {
        let saved = self.read().and_then(|file| saved_state(file.get(LABEL)?));
        let Some((position, maximized)) = saved else {
            return window.maximize();
        };
        let size = window.outer_size()?;
        if window.available_monitors()?.iter().any(|m| reachable(position, size, m)) {
            window.set_position(position)?;
        } else if let Some(primary) = window.primary_monitor()? {
            centre(window, &primary)?;
        }
        // moving the window clears its maximized state
        if maximized {
            window.maximize()?;
        }
        Ok(())
    }

    /// The window is about to close: asks Windows for its normal position, whatever its state is now.
    pub fn closing(&self, window: &WebviewWindow) {
        *self.closed.lock().unwrap() = placement(window);
    }

    /// Completes the file the plugin has just written.
    pub fn finish(&self) {
        let Some(closed) = self.closed.lock().unwrap().take() else { return };
        let Some(mut file) = self.read() else { return };
        let Some(state) = file.get_mut(LABEL).and_then(Value::as_object_mut) else { return };
        for (key, value) in [
            ("x", closed.position.x),
            ("y", closed.position.y),
            ("prev_x", closed.position.x),
            ("prev_y", closed.position.y),
        ] {
            state.insert(key.into(), value.into());
        }
        state.insert("maximized".into(), closed.maximized.into());
        if let Ok(json) = serde_json::to_vec_pretty(&file) {
            let _ = fs::write(&self.path, json);
        }
    }
}

/// Normal position and maximized state of a saved window; None if there is nothing usable.
fn saved_state(state: &Value) -> Option<(PhysicalPosition<i32>, bool)> {
    let number = |key: &str| state.get(key)?.as_i64().and_then(|n| i32::try_from(n).ok());
    if number("width")? <= 0 || number("height")? <= 0 {
        return None;
    }
    let maximized = state.get("maximized")?.as_bool()?;
    let (x, y) = if maximized { ("prev_x", "prev_y") } else { ("x", "y") };
    Some((PhysicalPosition::new(number(x)?, number(y)?), maximized))
}

/// Whether enough of the title bar is on the monitor to grab the window.
fn reachable(position: PhysicalPosition<i32>, size: PhysicalSize<u32>, monitor: &Monitor) -> bool {
    let area = monitor.work_area();
    let left = position.x.max(area.position.x);
    let right = (position.x + size.width as i32).min(area.position.x + area.size.width as i32);
    let top = position.y.max(area.position.y);
    let bottom = (position.y + TITLE_BAR_HEIGHT).min(area.position.y + area.size.height as i32);
    right - left >= REACHABLE_WIDTH && bottom - top >= TITLE_BAR_HEIGHT / 2
}

/// Centres the window on the monitor, shrunk to fit if it came from a larger one.
fn centre(window: &WebviewWindow, monitor: &Monitor) -> tauri::Result<()> {
    let area = *monitor.work_area();
    // first onto the monitor: its scale may change the size of the window
    window.set_position(area.position)?;
    let (inner, outer) = (window.inner_size()?, window.outer_size()?);
    let excess_width = outer.width.saturating_sub(area.size.width);
    let excess_height = outer.height.saturating_sub(area.size.height);
    if excess_width > 0 || excess_height > 0 {
        window.set_size(PhysicalSize::new(
            inner.width.saturating_sub(excess_width),
            inner.height.saturating_sub(excess_height),
        ))?;
    }
    let size = window.outer_size()?;
    window.set_position(PhysicalPosition::new(
        area.position.x + (area.size.width as i32 - size.width as i32) / 2,
        area.position.y + (area.size.height as i32 - size.height as i32) / 2,
    ))
}

fn placement(window: &WebviewWindow) -> Option<Closed> {
    let mut placement =
        WINDOWPLACEMENT { length: std::mem::size_of::<WINDOWPLACEMENT>() as u32, ..Default::default() };
    unsafe { GetWindowPlacement(window.hwnd().ok()?, &mut placement) }.ok()?;
    let shown = placement.showCmd;
    let maximized = shown == SW_SHOWMAXIMIZED.0 as u32
        || (shown == SW_SHOWMINIMIZED.0 as u32 && placement.flags.contains(WPF_RESTORETOMAXIMIZED));
    if !maximized && shown != SW_SHOWMINIMIZED.0 as u32 {
        // a normal window (snapped to a side included) is where it is seen
        return Some(Closed { position: window.outer_position().ok()?, maximized });
    }
    // rcNormalPosition does not count a taskbar at the top or left of the monitor
    let normal = placement.rcNormalPosition;
    let mut position = PhysicalPosition::new(normal.left, normal.top);
    let size = PhysicalSize::new((normal.right - normal.left) as u32, (normal.bottom - normal.top) as u32);
    if let Some(monitor) = window.available_monitors().ok()?.iter().find(|m| reachable(position, size, m)) {
        position.x += monitor.work_area().position.x - monitor.position().x;
        position.y += monitor.work_area().position.y - monitor.position().y;
    }
    Some(Closed { position, maximized })
}
