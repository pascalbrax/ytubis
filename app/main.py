import io
import json
import os
import sys
import queue
import shutil
import subprocess
import threading
import urllib.request
import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk, filedialog, messagebox
from urllib.parse import urlparse

import yt_dlp
from yt_dlp.utils import download_range_func
import pystray
from PIL import Image, ImageTk

YOUTUBE_HOSTS = {
    "youtube.com", "www.youtube.com", "m.youtube.com",
    "music.youtube.com", "youtu.be", "www.youtu.be",
}

# iOS/Android clients bypass YouTube's bot-detection that now gates the web client
YT_EXTRACTOR_ARGS = {"youtube": {"player_client": ["ios", "android", "web"]}}

MP4_QUALITY_KEYS = ["best", "1080p", "720p", "480p"]

SETTINGS_DIR = os.path.join(os.getenv("APPDATA") or os.path.expanduser("~"), "yTubis")
SETTINGS_PATH = os.path.join(SETTINGS_DIR, "settings.json")

STRINGS = {
    "en": {
        "app_title": "yTubis",
        "language_label": "Language:",
        "url_label": "YouTube URL:",
        "paste_btn": "Paste",
        "folder_label": "Save to folder:",
        "browse_btn": "Browse",
        "options_label": "Options",
        "format_mp3": "MP3 (audio only)",
        "format_mp4": "MP4 (video)",
        "quality_label": "Quality:",
        "embed_check": "Embed cover art & metadata (MP3)",
        "show_dialog_check": "Show completion dialog",
        "trim_check": "Trim audio (start/end)",
        "duration_label": "Duration: {duration}",
        "start_label": "Start:",
        "end_label": "End:",
        "download_btn": "Download",
        "thumbnail_placeholder": "Paste a YouTube link to preview the thumbnail",
        "thumbnail_loading": "Loading thumbnail...",
        "thumbnail_error": "Could not load thumbnail",
        "status_ready": "Ready.",
        "status_starting": "Starting...",
        "status_downloading": "Downloading... {speed}, ETA {eta}",
        "status_finished_converting": "Download finished, converting...",
        "status_postprocessing": "Converting: {name} ({status})...",
        "status_done": "Done: {title}",
        "status_error": "Error.",
        "log_ffmpeg_missing": (
            "Warning: ffmpeg not found. MP3 conversion and MP4 merging "
            "will not work until ffmpeg is available."
        ),
        "log_finished": "Finished: {title}",
        "log_error": "Error: {error}",
        "err_no_url": "Please paste a YouTube URL first.",
        "err_bad_url": "Only youtube.com / youtu.be links are supported.",
        "err_bad_folder": "Please choose a valid output folder.",
        "err_no_ffmpeg": (
            "ffmpeg was not found (bundled or on PATH). "
            "MP3/MP4 conversion cannot proceed."
        ),
        "err_bad_time": (
            "Invalid start/end time. Use mm:ss (or h:mm:ss), with start before "
            "end and both within the video duration."
        ),
        "ask_open_folder": "Download complete. Open output folder?",
        "best_quality": "Best available",
        "tray_show": "Show",
        "tray_exit": "Exit",
        "tray_tooltip": "yTubis",
    },
    "it": {
        "app_title": "yTubis",
        "language_label": "Lingua:",
        "url_label": "URL YouTube:",
        "paste_btn": "Incolla",
        "folder_label": "Salva nella cartella:",
        "browse_btn": "Sfoglia",
        "options_label": "Opzioni",
        "format_mp3": "MP3 (solo audio)",
        "format_mp4": "MP4 (video)",
        "quality_label": "Qualità:",
        "embed_check": "Incorpora copertina e metadati (MP3)",
        "show_dialog_check": "Mostra finestra di fine download",
        "trim_check": "Taglia audio (inizio/fine)",
        "duration_label": "Durata: {duration}",
        "start_label": "Inizio:",
        "end_label": "Fine:",
        "download_btn": "Scarica",
        "thumbnail_placeholder": "Incolla un link di YouTube per vedere l'anteprima",
        "thumbnail_loading": "Caricamento anteprima...",
        "thumbnail_error": "Impossibile caricare l'anteprima",
        "status_ready": "Pronto.",
        "status_starting": "Avvio...",
        "status_downloading": "Download in corso... {speed}, ETA {eta}",
        "status_finished_converting": "Download completato, conversione in corso...",
        "status_postprocessing": "Conversione: {name} ({status})...",
        "status_done": "Completato: {title}",
        "status_error": "Errore.",
        "log_ffmpeg_missing": (
            "Attenzione: ffmpeg non trovato. La conversione in MP3 e l'unione "
            "MP4 non funzioneranno finché ffmpeg non sarà disponibile."
        ),
        "log_finished": "Completato: {title}",
        "log_error": "Errore: {error}",
        "err_no_url": "Incolla prima un URL di YouTube.",
        "err_bad_url": "Sono supportati solo i link youtube.com / youtu.be.",
        "err_bad_folder": "Scegli una cartella di destinazione valida.",
        "err_no_ffmpeg": (
            "ffmpeg non trovato (integrato o nel PATH). Impossibile procedere "
            "con la conversione MP3/MP4."
        ),
        "err_bad_time": (
            "Inizio/fine non validi. Usa mm:ss (o h:mm:ss); l'inizio deve "
            "precedere la fine ed entrambi devono rientrare nella durata del video."
        ),
        "ask_open_folder": "Download completato. Aprire la cartella di destinazione?",
        "best_quality": "Migliore disponibile",
        "tray_show": "Mostra",
        "tray_exit": "Esci",
        "tray_tooltip": "yTubis",
    },
}

LANG_DISPLAY_BY_CODE = {"en": "English", "it": "Italiano"}
LANG_CODE_BY_DISPLAY = {v: k for k, v in LANG_DISPLAY_BY_CODE.items()}


def is_youtube_url(url: str) -> bool:
    try:
        parsed = urlparse(url.strip())
    except ValueError:
        return False
    if parsed.scheme not in ("http", "https"):
        return False
    return parsed.netloc.lower() in YOUTUBE_HOSTS


def resource_base_dir() -> str:
    if getattr(sys, "frozen", False):
        return getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


def find_ffmpeg_dir():
    bundled = os.path.join(resource_base_dir(), "ffmpeg")
    if os.path.isfile(os.path.join(bundled, "ffmpeg.exe")):
        return bundled
    system_ffmpeg = shutil.which("ffmpeg")
    if system_ffmpeg:
        return os.path.dirname(system_ffmpeg)
    return None


def find_icon_path():
    path = os.path.join(resource_base_dir(), "assets", "icon.ico")
    return path if os.path.isfile(path) else None


def open_folder(path: str):
    if sys.platform == "win32":
        os.startfile(path)
    elif sys.platform == "darwin":
        subprocess.Popen(["open", path])
    else:
        subprocess.Popen(["xdg-open", path])


def default_output_dir() -> str:
    downloads = os.path.join(os.path.expanduser("~"), "Downloads")
    return downloads if os.path.isdir(downloads) else os.path.expanduser("~")


def apply_base_fonts(root, size=11):
    for name in (
        "TkDefaultFont", "TkTextFont", "TkHeadingFont", "TkMenuFont",
        "TkCaptionFont", "TkSmallCaptionFont", "TkIconFont", "TkFixedFont",
    ):
        try:
            tkfont.nametofont(name).configure(size=size)
        except tk.TclError:
            pass
    style = ttk.Style()
    style.configure(".", font=(None, size))


def load_settings() -> dict:
    try:
        with open(SETTINGS_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_settings(data: dict):
    try:
        os.makedirs(SETTINGS_DIR, exist_ok=True)
        with open(SETTINGS_PATH, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
    except Exception:
        pass


def format_duration(seconds):
    if seconds is None:
        return "--:--"
    seconds = int(seconds)
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def parse_time_str(text: str):
    text = text.strip()
    if not text:
        return None
    parts = text.split(":")
    try:
        parts = [int(p) for p in parts]
    except ValueError:
        return None
    if any(p < 0 for p in parts):
        return None
    if len(parts) == 1:
        return parts[0]
    if len(parts) == 2:
        m, s = parts
        return m * 60 + s
    if len(parts) == 3:
        h, m, s = parts
        return h * 3600 + m * 60 + s
    return None


class DownloaderApp:
    def __init__(self, root: tk.Tk, icon_path):
        self.root = root
        self.icon_path = icon_path
        self.settings = load_settings()
        self.lang = self.settings.get("lang") if self.settings.get("lang") in STRINGS else "en"

        self.root.geometry("620x860")
        if sys.platform == "win32":
            self.root.resizable(False, False)
        else:
            self.root.minsize(620, 860)
            self.root.resizable(True, True)

        self.msg_queue = queue.Queue()
        self.worker_thread = None
        self.ffmpeg_dir = find_ffmpeg_dir()

        self._last_thumb_url = ""
        self._thumb_after_id = None
        self._thumb_state = "placeholder"
        self.thumbnail_photo = None
        self._current_duration = None

        self.tray_icon = None

        self._build_ui()
        self._load_settings_into_ui()
        self._apply_translations()
        self._on_format_change()
        self.root.after(100, self._poll_queue)
        self.root.protocol("WM_DELETE_WINDOW", self._hide_to_tray)

        self._setup_tray()

        if not self.ffmpeg_dir:
            self._log(self.T("log_ffmpeg_missing"))

    def T(self, key, **kwargs):
        text = STRINGS[self.lang][key]
        return text.format(**kwargs) if kwargs else text

    # ---------- UI ----------
    def _build_ui(self):
        pad = {"padx": 10, "pady": 6}

        lang_row = ttk.Frame(self.root)
        lang_row.pack(fill="x", padx=10, pady=(10, 0))
        self.language_label_w = ttk.Label(lang_row)
        self.language_label_w.pack(side="left")
        self.lang_var = tk.StringVar(value=LANG_DISPLAY_BY_CODE[self.lang])
        self.lang_combo = ttk.Combobox(
            lang_row, textvariable=self.lang_var, state="readonly", width=10,
            values=list(LANG_DISPLAY_BY_CODE.values()),
        )
        self.lang_combo.pack(side="left", padx=(6, 0))
        self.lang_combo.bind("<<ComboboxSelected>>", self._on_language_change)

        url_frame = ttk.Frame(self.root)
        url_frame.pack(fill="x", **pad)
        self.url_label_w = ttk.Label(url_frame)
        self.url_label_w.pack(anchor="w")
        entry_row = ttk.Frame(url_frame)
        entry_row.pack(fill="x", pady=(2, 0))
        self.url_var = tk.StringVar()
        self.url_entry = ttk.Entry(entry_row, textvariable=self.url_var)
        self.url_entry.pack(side="left", fill="x", expand=True)
        self.paste_btn = ttk.Button(entry_row, width=8, command=self._paste_url)
        self.paste_btn.pack(side="left", padx=(6, 0))
        self.url_var.trace_add("write", self._on_url_changed)

        thumb_outer = ttk.Frame(self.root)
        thumb_outer.pack(pady=(8, 0))
        thumb_container = tk.Frame(thumb_outer, width=320, height=180, bg="#d9d9d9")
        thumb_container.pack_propagate(False)
        thumb_container.pack()
        self.thumbnail_label = tk.Label(
            thumb_container, bg="#d9d9d9", wraplength=300, justify="center"
        )
        self.thumbnail_label.pack(fill="both", expand=True)

        out_frame = ttk.Frame(self.root)
        out_frame.pack(fill="x", **pad)
        self.folder_label_w = ttk.Label(out_frame)
        self.folder_label_w.pack(anchor="w")
        out_row = ttk.Frame(out_frame)
        out_row.pack(fill="x", pady=(2, 0))
        self.output_var = tk.StringVar(value=default_output_dir())
        ttk.Entry(out_row, textvariable=self.output_var).pack(
            side="left", fill="x", expand=True
        )
        self.browse_btn = ttk.Button(out_row, width=8, command=self._browse_folder)
        self.browse_btn.pack(side="left", padx=(6, 0))

        self.options_frame = ttk.LabelFrame(self.root)
        self.options_frame.pack(fill="x", **pad)

        self.format_var = tk.StringVar(value="mp3")
        fmt_row = ttk.Frame(self.options_frame)
        fmt_row.pack(fill="x", padx=8, pady=(8, 4))
        self.mp3_radio = ttk.Radiobutton(
            fmt_row, variable=self.format_var, value="mp3",
            command=self._on_format_change,
        )
        self.mp3_radio.pack(side="left")
        self.mp4_radio = ttk.Radiobutton(
            fmt_row, variable=self.format_var, value="mp4",
            command=self._on_format_change,
        )
        self.mp4_radio.pack(side="left", padx=(20, 0))

        quality_row = ttk.Frame(self.options_frame)
        quality_row.pack(fill="x", padx=8, pady=4)
        self.quality_label_w = ttk.Label(quality_row)
        self.quality_label_w.pack(side="left")
        self.mp3_quality_var = tk.StringVar(value="192 kbps")
        self.mp3_quality_combo = ttk.Combobox(
            quality_row, textvariable=self.mp3_quality_var, state="readonly",
            width=12, values=["128 kbps", "192 kbps", "320 kbps"],
        )
        self.mp4_quality_combo = ttk.Combobox(
            quality_row, state="readonly", width=16,
            values=self._mp4_quality_labels(),
        )
        self.mp4_quality_combo.current(0)
        self.mp3_quality_combo.pack(side="left", padx=(6, 0))

        self.embed_thumb_var = tk.BooleanVar(value=True)
        self.embed_check = ttk.Checkbutton(
            self.options_frame, variable=self.embed_thumb_var,
        )
        self.embed_check.pack(anchor="w", padx=8, pady=(0, 4))

        # MP3-only trim controls
        self.trim_frame = ttk.Frame(self.options_frame)
        self.duration_label_w = ttk.Label(self.trim_frame)
        self.duration_label_w.pack(anchor="w")

        self.trim_enabled_var = tk.BooleanVar(value=False)
        self.trim_check = ttk.Checkbutton(
            self.trim_frame, variable=self.trim_enabled_var,
            command=self._on_trim_toggle, state="disabled",
        )
        self.trim_check.pack(anchor="w", pady=(2, 2))

        trim_time_row = ttk.Frame(self.trim_frame)
        trim_time_row.pack(anchor="w", pady=(0, 6))
        self.start_label_w = ttk.Label(trim_time_row)
        self.start_label_w.pack(side="left")
        self.start_time_var = tk.StringVar(value="00:00")
        self.start_entry = ttk.Entry(
            trim_time_row, textvariable=self.start_time_var, width=8, state="disabled"
        )
        self.start_entry.pack(side="left", padx=(4, 16))
        self.end_label_w = ttk.Label(trim_time_row)
        self.end_label_w.pack(side="left")
        self.end_time_var = tk.StringVar(value="00:00")
        self.end_entry = ttk.Entry(
            trim_time_row, textvariable=self.end_time_var, width=8, state="disabled"
        )
        self.end_entry.pack(side="left", padx=(4, 0))

        self.trim_frame.pack(fill="x", padx=8, pady=(0, 4))

        self.show_dialog_var = tk.BooleanVar(value=True)
        self.show_dialog_check = ttk.Checkbutton(
            self.options_frame, variable=self.show_dialog_var,
        )
        self.show_dialog_check.pack(anchor="w", padx=8, pady=(0, 8))

        self.download_btn = ttk.Button(self.root, command=self._start_download)
        self.download_btn.pack(pady=(4, 8))

        self.progress = ttk.Progressbar(self.root, mode="determinate", maximum=100)
        self.progress.pack(fill="x", padx=10)

        self.status_var = tk.StringVar()
        ttk.Label(self.root, textvariable=self.status_var).pack(
            anchor="w", padx=10, pady=(4, 4)
        )

        log_frame = ttk.Frame(self.root)
        log_frame.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        self.log_text = tk.Text(log_frame, height=5, state="disabled", wrap="word")
        self.log_text.pack(fill="both", expand=True)

    def _mp4_quality_labels(self):
        return [self.T("best_quality"), "1080p", "720p", "480p"]

    def _apply_translations(self):
        self.root.title(self.T("app_title"))
        self.language_label_w.configure(text=self.T("language_label"))
        self.url_label_w.configure(text=self.T("url_label"))
        self.paste_btn.configure(text=self.T("paste_btn"))
        self.folder_label_w.configure(text=self.T("folder_label"))
        self.browse_btn.configure(text=self.T("browse_btn"))
        self.options_frame.configure(text=self.T("options_label"))
        self.mp3_radio.configure(text=self.T("format_mp3"))
        self.mp4_radio.configure(text=self.T("format_mp4"))
        self.quality_label_w.configure(text=self.T("quality_label"))
        self.embed_check.configure(text=self.T("embed_check"))
        self.trim_check.configure(text=self.T("trim_check"))
        self.duration_label_w.configure(
            text=self.T("duration_label", duration=format_duration(self._current_duration))
        )
        self.start_label_w.configure(text=self.T("start_label"))
        self.end_label_w.configure(text=self.T("end_label"))
        self.show_dialog_check.configure(text=self.T("show_dialog_check"))
        self.download_btn.configure(text=self.T("download_btn"))
        self.status_var.set(self.T("status_ready"))

        idx = self.mp4_quality_combo.current()
        self.mp4_quality_combo["values"] = self._mp4_quality_labels()
        self.mp4_quality_combo.current(idx if idx >= 0 else 0)

        if self._thumb_state == "placeholder":
            self.thumbnail_label.configure(text=self.T("thumbnail_placeholder"))
        elif self._thumb_state == "loading":
            self.thumbnail_label.configure(text=self.T("thumbnail_loading"))
        elif self._thumb_state == "error":
            self.thumbnail_label.configure(text=self.T("thumbnail_error"))

        self._rebuild_tray_menu()

    # ---------- Settings persistence ----------
    def _load_settings_into_ui(self):
        s = self.settings
        saved_dir = s.get("output_dir")
        if saved_dir and os.path.isdir(saved_dir):
            self.output_var.set(saved_dir)

        self.format_var.set(s.get("format", "mp3"))
        self.mp3_quality_var.set(s.get("mp3_quality", "192 kbps"))

        mp4_key = s.get("mp4_quality_key", "best")
        if mp4_key in MP4_QUALITY_KEYS:
            self.mp4_quality_combo.current(MP4_QUALITY_KEYS.index(mp4_key))

        self.embed_thumb_var.set(s.get("embed_thumb", True))
        self.show_dialog_var.set(s.get("show_completion_dialog", True))

    def _gather_settings(self) -> dict:
        idx = self.mp4_quality_combo.current()
        return {
            "lang": self.lang,
            "output_dir": self.output_var.get(),
            "format": self.format_var.get(),
            "mp3_quality": self.mp3_quality_var.get(),
            "mp4_quality_key": MP4_QUALITY_KEYS[idx if idx >= 0 else 0],
            "embed_thumb": self.embed_thumb_var.get(),
            "show_completion_dialog": self.show_dialog_var.get(),
        }

    def _save_settings(self):
        save_settings(self._gather_settings())

    def _on_language_change(self, event=None):
        code = LANG_CODE_BY_DISPLAY.get(self.lang_var.get(), "en")
        if code == self.lang:
            return
        self.lang = code
        self._apply_translations()
        self._save_settings()

    def _on_format_change(self):
        if self.format_var.get() == "mp3":
            self.mp4_quality_combo.pack_forget()
            self.mp3_quality_combo.pack(side="left", padx=(6, 0))
            self.embed_check.state(["!disabled"])
            self.trim_frame.pack(fill="x", padx=8, pady=(0, 4))
        else:
            self.mp3_quality_combo.pack_forget()
            self.mp4_quality_combo.pack(side="left", padx=(6, 0))
            self.embed_check.state(["disabled"])
            self.trim_frame.pack_forget()
        self._save_settings()

    def _on_trim_toggle(self):
        state = "normal" if self.trim_enabled_var.get() else "disabled"
        self.start_entry.configure(state=state)
        self.end_entry.configure(state=state)

    def _paste_url(self):
        try:
            clip = self.root.clipboard_get()
        except tk.TclError:
            return
        self.url_var.set(clip.strip())

    def _browse_folder(self):
        chosen = filedialog.askdirectory(initialdir=self.output_var.get() or os.getcwd())
        if chosen:
            self.output_var.set(chosen)
            self._save_settings()

    def _log(self, message: str):
        self.log_text.configure(state="normal")
        self.log_text.insert("end", message + "\n")
        self.log_text.see("end")
        self.log_text.configure(state="disabled")

    # ---------- Thumbnail preview & duration ----------
    def _on_url_changed(self, *args):
        if self._thumb_after_id:
            self.root.after_cancel(self._thumb_after_id)
        self._thumb_after_id = self.root.after(700, self._maybe_fetch_thumbnail)

    def _reset_duration(self):
        self._current_duration = None
        self.trim_enabled_var.set(False)
        self._on_trim_toggle()
        self.trim_check.configure(state="disabled")
        self.start_time_var.set("00:00")
        self.end_time_var.set("00:00")
        self.duration_label_w.configure(
            text=self.T("duration_label", duration=format_duration(None))
        )

    def _maybe_fetch_thumbnail(self):
        url = self.url_var.get().strip()
        if url == self._last_thumb_url:
            return
        if not is_youtube_url(url):
            self._last_thumb_url = ""
            self._thumb_state = "placeholder"
            self.thumbnail_photo = None
            self.thumbnail_label.configure(image="", text=self.T("thumbnail_placeholder"))
            self._reset_duration()
            return
        self._last_thumb_url = url
        self._thumb_state = "loading"
        self.thumbnail_label.configure(image="", text=self.T("thumbnail_loading"))
        self._reset_duration()
        threading.Thread(
            target=self._fetch_thumbnail_worker, args=(url,), daemon=True
        ).start()

    def _fetch_thumbnail_worker(self, url):
        try:
            opts = {
                "quiet": True, "no_warnings": True,
                "skip_download": True, "noplaylist": True,
                "extractor_args": YT_EXTRACTOR_ARGS,
            }
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(url, download=False)
        except Exception as e:  # noqa: BLE001
            self.msg_queue.put(("thumbnail_error", (url, str(e))))
            self.msg_queue.put(("duration", (url, None)))
            return

        self.msg_queue.put(("duration", (url, info.get("duration"))))

        thumb_url = info.get("thumbnail")
        if not thumb_url:
            self.msg_queue.put(("thumbnail_error", (url, "No thumbnail available")))
            return
        try:
            with urllib.request.urlopen(thumb_url, timeout=10) as resp:
                data = resp.read()
            img = Image.open(io.BytesIO(data)).convert("RGB")
            img.thumbnail((320, 180), Image.LANCZOS)
            self.msg_queue.put(("thumbnail", (url, img)))
        except Exception as e:  # noqa: BLE001
            self.msg_queue.put(("thumbnail_error", (url, str(e))))

    # ---------- Download flow ----------
    def _start_download(self):
        url = self.url_var.get().strip()
        output_dir = self.output_var.get().strip()

        if not url:
            messagebox.showerror(self.T("app_title"), self.T("err_no_url"))
            return
        if not is_youtube_url(url):
            messagebox.showerror(self.T("app_title"), self.T("err_bad_url"))
            return
        if not output_dir or not os.path.isdir(output_dir):
            messagebox.showerror(self.T("app_title"), self.T("err_bad_folder"))
            return
        if not self.ffmpeg_dir:
            messagebox.showerror(self.T("app_title"), self.T("err_no_ffmpeg"))
            return

        fmt = self.format_var.get()
        trim_range = None
        if fmt == "mp3" and self.trim_enabled_var.get():
            start_sec = parse_time_str(self.start_time_var.get())
            end_sec = parse_time_str(self.end_time_var.get())
            duration = self._current_duration
            valid = (
                start_sec is not None and end_sec is not None
                and start_sec >= 0 and end_sec > start_sec
                and (duration is None or end_sec <= duration + 1)
            )
            if not valid:
                messagebox.showerror(self.T("app_title"), self.T("err_bad_time"))
                return
            trim_range = (start_sec, end_sec)

        self.download_btn.configure(state="disabled")
        self.progress.stop()
        self.progress.configure(mode="determinate")
        self.progress["value"] = 0
        self.status_var.set(self.T("status_starting"))

        if fmt == "mp3":
            quality = self.mp3_quality_var.get().split()[0]
        else:
            idx = self.mp4_quality_combo.current()
            quality = MP4_QUALITY_KEYS[idx if idx >= 0 else 0]
        embed_thumb = self.embed_thumb_var.get()

        self._save_settings()

        self.worker_thread = threading.Thread(
            target=self._run_download,
            args=(url, output_dir, fmt, quality, embed_thumb, trim_range),
            daemon=True,
        )
        self.worker_thread.start()

    def _run_download(self, url, output_dir, fmt, quality, embed_thumb, trim_range):
        def hook(d):
            self.msg_queue.put(("progress", d))

        def pp_hook(d):
            self.msg_queue.put(("postprocess", d))

        ydl_opts = {
            "noplaylist": True,
            "restrictfilenames": True,
            "outtmpl": os.path.join(output_dir, "%(title)s.%(ext)s"),
            "ffmpeg_location": self.ffmpeg_dir,
            "progress_hooks": [hook],
            "postprocessor_hooks": [pp_hook],
            "quiet": True,
            "no_warnings": True,
            "extractor_args": YT_EXTRACTOR_ARGS,
        }

        if fmt == "mp3":
            postprocessors = [
                {
                    "key": "FFmpegExtractAudio",
                    "preferredcodec": "mp3",
                    "preferredquality": quality,
                },
                {"key": "FFmpegMetadata"},
            ]
            if embed_thumb:
                ydl_opts["writethumbnail"] = True
                postprocessors.append({"key": "EmbedThumbnail"})
            ydl_opts["format"] = "bestaudio/best"
            ydl_opts["postprocessors"] = postprocessors
            if trim_range:
                ydl_opts["download_ranges"] = download_range_func(None, [trim_range])
                ydl_opts["force_keyframes_at_cuts"] = True
        else:
            if quality == "best":
                ydl_opts["format"] = "bestvideo+bestaudio/best"
            else:
                height = quality.rstrip("p")
                ydl_opts["format"] = (
                    f"bestvideo[height<={height}]+bestaudio/best[height<={height}]"
                )
            ydl_opts["merge_output_format"] = "mp4"

        try:
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(url, download=True)
                title = info.get("title", "video")
            self.msg_queue.put(("done", title))
        except yt_dlp.utils.DownloadError as e:
            self.msg_queue.put(("error", str(e)))
        except Exception as e:  # noqa: BLE001
            self.msg_queue.put(("error", f"Unexpected error: {e}"))

    def _poll_queue(self):
        try:
            while True:
                kind, payload = self.msg_queue.get_nowait()
                if kind == "progress":
                    self._handle_progress(payload)
                elif kind == "postprocess":
                    status = payload.get("status", "")
                    name = payload.get("postprocessor", "")
                    self.status_var.set(
                        self.T("status_postprocessing", status=status, name=name)
                    )
                elif kind == "done":
                    self._finish_progress()
                    self.status_var.set(self.T("status_done", title=payload))
                    self._log(self.T("log_finished", title=payload))
                    self.download_btn.configure(state="normal")
                    if self.show_dialog_var.get():
                        if messagebox.askyesno(self.T("app_title"), self.T("ask_open_folder")):
                            open_folder(self.output_var.get())
                elif kind == "error":
                    self._finish_progress(reset=True)
                    self.status_var.set(self.T("status_error"))
                    self._log(self.T("log_error", error=payload))
                    self.download_btn.configure(state="normal")
                    messagebox.showerror(self.T("app_title"), payload)
                elif kind == "duration":
                    req_url, duration = payload
                    if req_url == self._last_thumb_url:
                        self._current_duration = duration
                        self.duration_label_w.configure(
                            text=self.T("duration_label", duration=format_duration(duration))
                        )
                        if duration:
                            self.trim_check.configure(state="normal")
                            self.end_time_var.set(format_duration(duration))
                elif kind == "thumbnail":
                    req_url, img = payload
                    if req_url == self._last_thumb_url:
                        photo = ImageTk.PhotoImage(img)
                        self.thumbnail_photo = photo
                        self._thumb_state = "loaded"
                        self.thumbnail_label.configure(image=photo, text="")
                elif kind == "thumbnail_error":
                    req_url, _err = payload
                    if req_url == self._last_thumb_url:
                        self._thumb_state = "error"
                        self.thumbnail_label.configure(
                            image="", text=self.T("thumbnail_error")
                        )
        except queue.Empty:
            pass
        self.root.after(100, self._poll_queue)

    def _handle_progress(self, d):
        status = d.get("status")
        if status == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate")
            downloaded = d.get("downloaded_bytes", 0)
            if total:
                self.progress["value"] = downloaded / total * 75
            speed = d.get("speed")
            speed_str = f"{speed / 1024:.0f} KB/s" if speed else "..."
            eta = d.get("eta")
            eta_str = f"{eta}s" if eta is not None else "?"
            self.status_var.set(self.T("status_downloading", speed=speed_str, eta=eta_str))
        elif status == "finished":
            self.progress.configure(mode="determinate")
            self.progress["value"] = 75
            self.progress.configure(mode="indeterminate")
            self.progress.start(15)
            self.status_var.set(self.T("status_finished_converting"))

    def _finish_progress(self, reset=False):
        self.progress.stop()
        self.progress.configure(mode="determinate")
        self.progress["value"] = 0 if reset else 100

    # ---------- System tray ----------
    def _setup_tray(self):
        if not self.icon_path:
            return
        image = Image.open(self.icon_path)
        self.tray_icon = pystray.Icon("ytubis", image, self.T("tray_tooltip"))
        self.tray_icon.menu = self._tray_menu()
        threading.Thread(target=self.tray_icon.run, daemon=True).start()

    def _tray_menu(self):
        return pystray.Menu(
            pystray.MenuItem(self.T("tray_show"), self._tray_show, default=True),
            pystray.MenuItem(self.T("tray_exit"), self._tray_exit),
        )

    def _rebuild_tray_menu(self):
        if not self.tray_icon:
            return
        self.tray_icon.menu = self._tray_menu()
        self.tray_icon.title = self.T("tray_tooltip")

    def _tray_show(self, icon=None, item=None):
        self.root.after(0, self._restore_window)

    def _restore_window(self):
        self.root.deiconify()
        self.root.lift()
        self.root.focus_force()

    def _hide_to_tray(self):
        self.root.withdraw()

    def _tray_exit(self, icon=None, item=None):
        self._save_settings()
        if self.tray_icon:
            self.tray_icon.stop()
        self.root.after(0, self.root.destroy)


def main():
    root = tk.Tk()
    apply_base_fonts(root, size=11)
    try:
        style = ttk.Style()
        if sys.platform == "win32":
            if "vista" in style.theme_names():
                style.theme_use("vista")
        elif "clam" in style.theme_names():
            style.theme_use("clam")
    except tk.TclError:
        pass

    icon_path = find_icon_path()
    if icon_path:
        try:
            root.iconbitmap(default=icon_path)
        except tk.TclError:
            pass

    DownloaderApp(root, icon_path)
    root.mainloop()


if __name__ == "__main__":
    main()
