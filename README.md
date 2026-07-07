# yTubis

Small Windows desktop app (Tkinter GUI) that wraps the [yt-dlp](https://github.com/yt-dlp/yt-dlp)
library to download a single YouTube video and save it as MP3 (audio) or MP4 (video).
Only `youtube.com` / `youtu.be` links are accepted.

## Project layout

```
yt2mp3-gui/
  app/main.py        GUI + download logic
  build/build.ps1     One-shot script: venv, deps, ffmpeg, PyInstaller -> dist\yTubis.exe
  requirements.txt
```

## Run from source (development)

```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python app\main.py
```

Without a bundled `ffmpeg\ffmpeg.exe` next to `main.py`, the app falls back to
`ffmpeg` on your system `PATH`. If neither is found, downloads are blocked
(MP3 extraction and MP4 audio/video merging both require ffmpeg).

## Build the single EXE

```powershell
.\build\build.ps1
```

This script:
1. Creates a local `.venv` and installs `requirements.txt`.
2. Downloads the ffmpeg "essentials" Windows build from gyan.dev (official,
   widely-used static build source referenced by ffmpeg.org) if
   `ffmpeg\ffmpeg.exe` isn't already present, and copies `ffmpeg.exe` locally.
3. Runs PyInstaller in `--onefile --windowed` mode, embedding `ffmpeg.exe`
   and the app icon inside the executable.

Result: `dist\yTubis.exe` — a single file, no installation required. Expect
~100-150 MB due to the bundled ffmpeg binary.

## Features

- English / Italian UI, switchable at runtime.
- Thumbnail preview: pasting a valid YouTube link fetches and shows the
  video's thumbnail.
- MP3 mode shows the video duration and lets you optionally trim to a
  start/end time range before extraction (uses yt-dlp's `download_ranges`
  with keyframe-accurate cuts, so only the selected section is downloaded).
- Optional "show completion dialog" toggle — disable it to skip the
  open-folder prompt after each download.
- Progress bar covers both the download and the conversion/merge phase.
- Settings (language, output folder, format, quality, checkboxes) persist
  across runs in `%APPDATA%\yTubis\settings.json`.

## Notes

- Playlists: if a playlist URL is pasted, only the single referenced video is
  downloaded (`noplaylist: True`).
- MP3 quality: 128/192/320 kbps, with optional embedded cover art + metadata.
- MP4 quality: best available, or capped at 1080p/720p/480p.
- Respect YouTube's Terms of Service and copyright law for whatever you
  download — this tool doesn't grant any additional rights to content.
