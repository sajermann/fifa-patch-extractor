"""Decode an SPS recording on demand for the native browser audio controls."""
import hashlib
import logging
import os
import shutil
import subprocess
import sys
from functools import cache
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock
from wave import Error as WaveError, open as open_wave

from fpx import chants

from . import settings

log = logging.getLogger(__name__)
_decode_lock = Lock()


class PreviewError(Exception):
    """The browser preview could not be prepared."""


def decoder() -> str | None:
    folder = Path(sys._MEIPASS, 'audio_decoder') if settings.FROZEN else Path(settings.APP_DIR, 'tools', 'audio_decoder')
    bundled = folder / 'vgmstream-cli.exe'
    return str(bundled) if bundled.is_file() else shutil.which('vgmstream-cli')


@cache
def _session_files() -> TemporaryDirectory:
    return TemporaryDirectory(prefix='fpx-chants-')


def wav_file(exe: str, files, chant: chants.Chant) -> Path:
    stamp = files.stamp(chant.source_path)
    if stamp is None:
        raise PreviewError('chant bank missing')
    key = hashlib.sha256(f'{stamp}|{chant.offset}'.encode()).hexdigest()
    # Multiple range requests for the same sound share a complete file.
    with _decode_lock:
        folder = Path(_session_files().name)
        target = folder / f'{key}.wav'
        if target.is_file():
            return target
        with TemporaryDirectory(dir=folder) as temp:
            source = Path(temp, 'chant.sps')
            decoded = Path(temp, 'chant.wav')
            try:
                source.write_bytes(chants.read_sps(files, chant))
                result = subprocess.run([exe, '-i', '-o', str(decoded), str(source)], stdin=subprocess.DEVNULL,
                                        capture_output=True,
                                        timeout=30, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
                if result.returncode:
                    diagnostics = (result.stderr or result.stdout).decode(errors='replace').strip()
                    log.warning('Audio decoder failed for %s (%#x): %s', chant.id, result.returncode, diagnostics)
                    raise PreviewError(f'vgmstream {result.returncode:#x}')
                with open_wave(str(decoded), 'rb') as wav:
                    if not wav.getnframes():
                        raise PreviewError('empty audio preview')
                os.replace(decoded, target)
            except (OSError, ValueError, EOFError, WaveError, subprocess.TimeoutExpired) as error:
                log.warning('Cannot preview chant %s: %s', chant.id, error)
                code = getattr(error, 'winerror', None) or getattr(error, 'errno', None)
                reason = f'{type(error).__name__} {code}' if code else type(error).__name__
                raise PreviewError(reason) from error
    return target
