# Desktop app (Tauri)

Packaging only: development stays web (`start.bat`). The desktop app is a Tauri window that starts the packaged
backend (`backend/fpx-backend.spec`, PyInstaller) on a free local port and shows the interface it serves.

- **Portable only:** there is no installer. Unzip and run; to remove the app, delete its folder. The app never writes
  to the game folder, so there is nothing to undo there.
- **Data folder** (`FPX_DATA_DIR`): `data\` next to the executable; if that folder is not writable,
  `%LOCALAPPDATA%\FIFA Patch Extractor\data\`. Backend log: `<data>\logs\backend.log`.
- **Window state:** position, size and maximized are kept in `<data>\window-state.json`
  (`tauri-plugin-window-state`, completed by `src-tauri/src/window_state.rs`).

## Build

Needs Node, Rust (MSVC toolchain + Visual Studio Build Tools) and Python with `backend/requirements-build.txt`:

```
python -m pip install -r backend/requirements-build.txt
./desktop/build.ps1            # or: ./desktop/build.ps1 -Python <path to python.exe>
```

Output in `desktop/release/`: the portable zip. GitHub Actions
(`.github/workflows/release.yml`) does the same on a `v*` tag and creates a draft release.
The version lives only in `src-tauri/tauri.conf.json` (the interface reads it too, through `vite.config.ts`). The
workflow refuses a tag that does not match it: `v0.1.0` ⇔ `"version": "0.1.0"` is a release; `v0.1.0-<suffix>`
(e.g. `v0.1.0-dev`) is a test build, published as a pre-release.
