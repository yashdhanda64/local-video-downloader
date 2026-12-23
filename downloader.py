"""yt-dlp wrapper: URL validation, metadata extraction, error mapping, and downloading."""

from __future__ import annotations

import os
import re
import shutil
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlparse

import yt_dlp
from yt_dlp.utils import DownloadError, ExtractorError

ALLOWED_HOSTS = {
    "youtube.com",
    "www.youtube.com",
    "m.youtube.com",
    "music.youtube.com",
    "youtu.be",
    "www.youtu.be",
    "youtube-nocookie.com",
    "www.youtube-nocookie.com",
}

ANSI_ESCAPE_RE = re.compile(r"\x1b\[[0-9;]*m")


class DownloadCancelledError(Exception):
    """Raised when a user cancels an active download."""


class UserFacingError(Exception):
    """Error carrying a clear, sanitized message suitable for display in the UI."""

    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def strip_ansi(text: str) -> str:
    return ANSI_ESCAPE_RE.sub("", text or "").strip()


def detect_environment() -> dict[str, Any]:
    """Check availability of FFmpeg and supported JS runtimes for yt-dlp."""
    ffmpeg_path = shutil.which("ffmpeg")
    deno_path = shutil.which("deno")
    node_path = shutil.which("node")

    js_runtime = None
    js_runtime_path = None
    if deno_path:
        js_runtime = "deno"
        js_runtime_path = deno_path
    elif node_path:
        js_runtime = "node"
        js_runtime_path = node_path

    return {
        "ffmpeg_available": bool(ffmpeg_path),
        "ffmpeg_path": ffmpeg_path,
        "deno_available": bool(deno_path),
        "node_available": bool(node_path),
        "js_runtime": js_runtime,
        "js_runtime_path": js_runtime_path,
        "yt_dlp_version": getattr(yt_dlp.version, "__version__", "unknown"),
    }


def _js_runtime_opts() -> dict[str, Any]:
    """Return yt-dlp js_runtimes config preferring Deno, falling back to Node.js."""
    deno_path = shutil.which("deno")
    if deno_path:
        return {"js_runtimes": {"deno": {"path": deno_path}}}

    node_path = shutil.which("node")
    if node_path:
        return {"js_runtimes": {"node": {"path": node_path}}}

    return {}


def validate_youtube_url(raw_url: str) -> str:
    """Validate that input is a clean http(s) YouTube URL."""
    url = (raw_url or "").strip()
    if not url:
        raise UserFacingError("Please enter a YouTube URL.", 400)

    if len(url) > 2048:
        raise UserFacingError("That URL is too long to be valid.", 400)

    if "://" not in url:
        url = f"https://{url}"

    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"}:
        raise UserFacingError("Only HTTP/HTTPS YouTube URLs are supported.", 400)

    hostname = (parsed.hostname or "").lower().rstrip(".")
    if hostname not in ALLOWED_HOSTS:
        raise UserFacingError(
            "Please enter a valid YouTube video URL (youtube.com or youtu.be).",
            400,
        )

    path = parsed.path or ""
    if hostname in {"youtu.be", "www.youtu.be"}:
        if len(path.strip("/")) < 1:
            raise UserFacingError(
                "This youtu.be link is missing a video ID.",
                400,
            )
    else:
        has_video_route = (
            path.startswith("/watch")
            or path.startswith("/shorts/")
            or path.startswith("/live/")
            or path.startswith("/embed/")
        )
        if not has_video_route:
            raise UserFacingError(
                "Please paste a direct link to a YouTube video (watch, Shorts, or youtu.be).",
                400,
            )
        if path.startswith("/watch") and "v=" not in (parsed.query or ""):
            raise UserFacingError(
                "This YouTube watch URL is missing the video ID (?v=...).",
                400,
            )

    return url


def format_duration(seconds: int | float | None) -> str:
    if seconds is None:
        return "Live / Unknown"
    total = max(0, int(seconds))
    hours, remainder = divmod(total, 3600)
    minutes, secs = divmod(remainder, 60)
    if hours > 0:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes}:{secs:02d}"


def format_bytes(num_bytes: int | float | None) -> str | None:
    if num_bytes is None or num_bytes <= 0:
        return None
    units = ["B", "KB", "MB", "GB", "TB"]
    value = float(num_bytes)
    for unit in units:
        if value < 1024 or unit == units[-1]:
            return f"{value:.1f} {unit}" if unit != "B" else f"{int(value)} B"
        value /= 1024
    return f"{value:.1f} TB"


def format_speed(bytes_per_sec: float | None) -> str | None:
    if not bytes_per_sec or bytes_per_sec <= 0:
        return None
    text = format_bytes(bytes_per_sec)
    return f"{text}/s" if text else None


def format_eta(seconds: int | float | None) -> str | None:
    if seconds is None or seconds < 0:
        return None
    total = int(seconds)
    hours, rem = divmod(total, 3600)
    minutes, secs = divmod(rem, 60)
    if hours > 0:
        return f"{hours:d}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"


def map_yt_dlp_error(exc: Exception) -> str:
    """Convert raw yt-dlp exceptions into clear user-facing error messages."""
    raw = strip_ansi(str(exc))
    low = raw.lower()

    if "private video" in low:
        return "This video is private and cannot be downloaded."
    if "members-only" in low or "join this channel" in low or "members only" in low:
        return "This video is for channel members only and cannot be downloaded."
    if "sign in to confirm your age" in low or "age-restricted" in low or "age restricted" in low:
        return "This video is age-restricted and requires signing in to YouTube."
    if "sign in to confirm you're not a bot" in low or "confirm you’re not a bot" in low:
        return "YouTube asked to verify you're not a bot. Try again later or ensure Deno is installed."
    if "copyright" in low:
        return "This video is unavailable due to a copyright claim."
    if "not available in your country" in low or "geo-restricted" in low or "blocked it in your country" in low:
        return "This video is blocked or geo-restricted in your region."
    if "has been removed" in low or "account associated with this video has been terminated" in low:
        return "This video has been removed or deleted from YouTube."
    if "video unavailable" in low or "this video is unavailable" in low or "is unavailable" in low:
        return "This video is unavailable (it may be deleted, private, or region-locked)."
    if "incomplete youtube id" in low or "unsupported url" in low or "not a valid url" in low:
        return "Invalid or unsupported YouTube URL. Please check the link and try again."
    if "live event will begin" in low or "premieres in" in low:
        return "This livestream or premiere has not started yet."
    if "is live" in low and "not available" in low:
        return "Live streams cannot be downloaded with this tool right now."
    if "ffmpeg" in low and ("not found" in low or "not installed" in low or "requested format is not available" in low):
        return "FFmpeg is required to merge video/audio or convert to MP3. Install FFmpeg and restart the app."
    if "requested format is not available" in low:
        return "The selected format or resolution is not available for this video. Try another resolution."
    if "http error 403" in low or "403: forbidden" in low:
        return "YouTube denied access (HTTP 403). Updating yt-dlp and ensuring Deno is installed usually fixes this."
    if "http error 404" in low:
        return "This video could not be found (HTTP 404)."
    if "http error 429" in low or "too many requests" in low:
        return "Too many requests to YouTube (rate-limited). Please wait a moment and try again."
    if "timed out" in low or "name or service not known" in low or "failed to establish a new connection" in low or "getaddrinfo failed" in low:
        return "Network error while contacting YouTube. Check your internet connection and try again."

    # Remove leading "ERROR: [youtube] <id>: " noise for readability
    cleaned = re.sub(r"^ERROR:\s*(\[[^\]]+\]\s*)*", "", raw).strip()
    cleaned = re.sub(r"^[A-Za-z0-9_-]{11}:\s*", "", cleaned).strip()
    if cleaned:
        return f"Could not process video: {cleaned}"
    return "An unexpected error occurred while processing this YouTube video."


def _resolution_badge(height: int) -> str | None:
    if height >= 4320:
        return "8K"
    if height >= 2160:
        return "4K"
    if height >= 1440:
        return "2K"
    if height >= 1080:
        return "HD"
    if height >= 720:
        return "HD"
    return None


def _estimate_size(fmt: dict[str, Any]) -> int | None:
    size = fmt.get("filesize") or fmt.get("filesize_approx")
    return int(size) if size and size > 0 else None


def _build_resolutions(formats: list[dict[str, Any]], best_audio_size: int | None) -> list[dict[str, Any]]:
    by_height: dict[int, dict[str, Any]] = {}

    for fmt in formats:
        height = fmt.get("height")
        vcodec = fmt.get("vcodec")
        if not height or not isinstance(height, int) or height < 144:
            continue
        if not vcodec or vcodec == "none":
            continue

        ext = (fmt.get("ext") or "").lower()
        fps = fmt.get("fps") or 0
        has_audio = bool(fmt.get("acodec") and fmt.get("acodec") != "none")
        raw_size = _estimate_size(fmt)
        total_est = raw_size if (has_audio or not raw_size) else (raw_size + (best_audio_size or 0))
        is_mp4 = ext == "mp4"

        candidate = {
            "height": height,
            "fps": fps,
            "is_mp4": is_mp4,
            "tbr": fmt.get("tbr") or 0,
            "size_bytes": total_est,
        }

        existing = by_height.get(height)
        if existing is None:
            by_height[height] = candidate
            continue

        # Prefer MP4 container, then higher fps, then higher bitrate
        new_score = (int(candidate["is_mp4"]), candidate["fps"], candidate["tbr"])
        old_score = (int(existing["is_mp4"]), existing["fps"], existing["tbr"])
        if new_score > old_score:
            if not candidate["size_bytes"] and existing["size_bytes"]:
                candidate["size_bytes"] = existing["size_bytes"]
            by_height[height] = candidate

    options: list[dict[str, Any]] = []
    for height in sorted(by_height.keys(), reverse=True):
        item = by_height[height]
        size_text = f"~{format_bytes(item['size_bytes'])}" if item["size_bytes"] else None
        options.append(
            {
                "height": height,
                "label": f"{height}p",
                "badge": _resolution_badge(height),
                "fps": item["fps"] or None,
                "size_bytes": item["size_bytes"],
                "size_formatted": size_text,
            }
        )

    if not options:
        options.append(
            {
                "height": "best",
                "label": "Best available",
                "badge": "Auto",
                "fps": None,
                "size_bytes": None,
                "size_formatted": None,
            }
        )

    return options


def fetch_video_info(raw_url: str) -> dict[str, Any]:
    """Extract metadata and available resolutions for a single YouTube video."""
    url = validate_youtube_url(raw_url)

    ydl_opts: dict[str, Any] = {
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        "skip_download": True,
        "socket_timeout": 20,
        **_js_runtime_opts(),
    }

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=False)
    except (DownloadError, ExtractorError) as exc:
        raise UserFacingError(map_yt_dlp_error(exc), 400) from exc
    except Exception as exc:
        raise UserFacingError(map_yt_dlp_error(exc), 500) from exc

    if not info:
        raise UserFacingError("Could not retrieve video metadata.", 404)

    # If a playlist slipped through somehow, grab the first entry
    if info.get("_type") == "playlist":
        entries = [e for e in (info.get("entries") or []) if e]
        if not entries:
            raise UserFacingError("This playlist appears to be empty or unavailable.", 404)
        info = entries[0]

    formats = info.get("formats") or []
    audio_formats = [
        f for f in formats
        if f.get("acodec") and f.get("acodec") != "none" and (not f.get("vcodec") or f.get("vcodec") == "none")
    ]
    best_audio = max(audio_formats, key=lambda f: f.get("abr") or f.get("tbr") or 0, default=None)
    best_audio_size = _estimate_size(best_audio) if best_audio else None

    thumbnail = info.get("thumbnail") or ""
    if not thumbnail and info.get("thumbnails"):
        thumbnail = info["thumbnails"][-1].get("url") or ""

    return {
        "id": info.get("id") or "",
        "title": info.get("title") or "Untitled video",
        "uploader": info.get("uploader") or info.get("channel") or "Unknown channel",
        "duration": info.get("duration"),
        "duration_formatted": format_duration(info.get("duration")),
        "thumbnail": thumbnail,
        "view_count": info.get("view_count"),
        "webpage_url": info.get("webpage_url") or url,
        "is_live": bool(info.get("is_live")),
        "resolutions": _build_resolutions(formats, best_audio_size),
        "audio_size_formatted": format_bytes(best_audio_size),
    }


def _build_format_selector(mode: str, height: int | str | None) -> str:
    if mode == "audio":
        return "bestaudio/best"

    if height and str(height).isdigit():
        h = int(height)
        return (
            f"bestvideo[height<={h}][ext=mp4]+bestaudio[ext=m4a]/"
            f"bestvideo[height<={h}]+bestaudio/"
            f"best[height<={h}][ext=mp4]/"
            f"best[height<={h}]"
        )

    return "bestvideo[ext=mp4]+bestaudio[ext=m4a]/bestvideo+bestaudio/best[ext=mp4]/best"


def _find_output_file(job_dir: Path, preferred_ext: str | None = None) -> Path | None:
    """Locate the final downloaded output file inside a job directory."""
    candidates = [
        p for p in job_dir.iterdir()
        if p.is_file() and not p.name.endswith((".part", ".ytdl", ".temp"))
    ]
    if not candidates:
        return None
    if preferred_ext:
        matching = [p for p in candidates if p.suffix.lower() == f".{preferred_ext.lower()}"]
        if matching:
            return max(matching, key=lambda p: p.stat().st_mtime)
    return max(candidates, key=lambda p: p.stat().st_mtime)


def run_download(
    *,
    url: str,
    mode: str,
    height: int | str | None,
    job_dir: Path,
    on_update: Callable[[dict[str, Any]], None],
    is_cancelled: Callable[[], bool],
) -> Path:
    """Download video (merged MP4) or audio (MP3) into job_dir, emitting progress updates."""
    env = detect_environment()
    if mode == "audio" and not env["ffmpeg_available"]:
        raise UserFacingError(
            "FFmpeg is not installed or not in PATH. It is required to convert audio to MP3.",
            500,
        )

    job_dir.mkdir(parents=True, exist_ok=True)
    stream_tracker: dict[str, Any] = {
        "files_seen": [],
        "final_path": None,
    }

    def progress_hook(data: dict[str, Any]) -> None:
        if is_cancelled():
            raise DownloadCancelledError("Download cancelled by user.")

        status = data.get("status")
        filename = data.get("filename") or ""
        if filename and filename not in stream_tracker["files_seen"]:
            stream_tracker["files_seen"].append(filename)

        stream_idx = len(stream_tracker["files_seen"])
        info_dict = data.get("info_dict") or {}
        has_video = bool(info_dict.get("vcodec") and info_dict.get("vcodec") != "none")
        has_audio = bool(info_dict.get("acodec") and info_dict.get("acodec") != "none")

        if status == "downloading":
            downloaded = data.get("downloaded_bytes") or 0
            total = data.get("total_bytes") or data.get("total_bytes_estimate") or 0
            raw_pct = (downloaded / total * 100.0) if total > 0 else 0.0
            raw_pct = max(0.0, min(100.0, raw_pct))

            if mode == "audio":
                overall_pct = raw_pct * 0.90
                stage = "Downloading audio…"
            else:
                if has_video and not has_audio:
                    overall_pct = raw_pct * 0.80
                    stage = "Downloading video stream…"
                elif has_audio and not has_video:
                    overall_pct = 80.0 + (raw_pct * 0.15)
                    stage = "Downloading audio stream…"
                elif stream_idx >= 2:
                    overall_pct = 80.0 + (raw_pct * 0.15)
                    stage = "Downloading audio stream…"
                else:
                    overall_pct = raw_pct * 0.92
                    stage = "Downloading video…"

            dl_text = format_bytes(downloaded) or "0 B"
            total_text = format_bytes(total)
            size_text = f"{dl_text} / {total_text}" if total_text else dl_text

            on_update(
                {
                    "status": "downloading",
                    "stage": stage,
                    "percent": round(overall_pct, 1),
                    "speed": format_speed(data.get("speed")),
                    "eta": format_eta(data.get("eta")),
                    "size_text": size_text,
                }
            )
        elif status == "finished":
            if mode == "audio":
                on_update(
                    {
                        "status": "converting",
                        "stage": "Converting audio to MP3…",
                        "percent": 92.0,
                        "speed": None,
                        "eta": None,
                    }
                )
            elif stream_idx >= 2:
                on_update(
                    {
                        "status": "merging",
                        "stage": "Merging video and audio into MP4…",
                        "percent": 96.0,
                        "speed": None,
                        "eta": None,
                    }
                )
            else:
                on_update(
                    {
                        "status": "downloading",
                        "stage": "Stream downloaded, preparing next step…",
                        "percent": 82.0 if not has_audio else 94.0,
                        "speed": None,
                        "eta": None,
                    }
                )

    def postprocessor_hook(data: dict[str, Any]) -> None:
        if is_cancelled():
            raise DownloadCancelledError("Download cancelled by user.")

        status = data.get("status")
        pp = (data.get("postprocessor") or "").lower()
        info_dict = data.get("info_dict") or {}

        if status == "started":
            if "extractaudio" in pp or mode == "audio":
                on_update(
                    {
                        "status": "converting",
                        "stage": "Converting audio to MP3…",
                        "percent": 94.0,
                        "speed": None,
                        "eta": None,
                    }
                )
            elif "merger" in pp:
                on_update(
                    {
                        "status": "merging",
                        "stage": "Merging video and audio into MP4…",
                        "percent": 96.0,
                        "speed": None,
                        "eta": None,
                    }
                )
        elif status == "finished":
            filepath = info_dict.get("filepath")
            if filepath:
                stream_tracker["final_path"] = Path(filepath)

    outtmpl = str(
        job_dir
        / (
            "%(title).100s [MP3].%(ext)s"
            if mode == "audio"
            else "%(title).100s [%(height)sp].%(ext)s"
        )
    )

    ydl_opts: dict[str, Any] = {
        "format": _build_format_selector(mode, height),
        "outtmpl": outtmpl,
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "progress_hooks": [progress_hook],
        "postprocessor_hooks": [postprocessor_hook],
        "socket_timeout": 30,
        "retries": 3,
        "fragment_retries": 3,
        "windowsfilenames": os.name == "nt",
        **_js_runtime_opts(),
    }

    if mode == "audio":
        ydl_opts["postprocessors"] = [
            {
                "key": "FFmpegExtractAudio",
                "preferredcodec": "mp3",
                "preferredquality": "192",
            }
        ]
    elif env["ffmpeg_available"]:
        ydl_opts["merge_output_format"] = "mp4"

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=True)
    except DownloadCancelledError:
        raise
    except (DownloadError, ExtractorError) as exc:
        raise UserFacingError(map_yt_dlp_error(exc), 400) from exc
    except Exception as exc:
        raise UserFacingError(map_yt_dlp_error(exc), 500) from exc

    # Resolve final output file securely within job_dir
    final_file: Path | None = stream_tracker.get("final_path")
    if final_file and final_file.exists():
        resolved = final_file.resolve()
        if not resolved.is_relative_to(job_dir.resolve()):
            final_file = None

    if not final_file or not final_file.exists():
        if isinstance(info, dict):
            req_dls = info.get("requested_downloads") or []
            if req_dls and req_dls[0].get("filepath"):
                cand = Path(req_dls[0]["filepath"])
                if cand.exists() and cand.resolve().is_relative_to(job_dir.resolve()):
                    final_file = cand

    if not final_file or not final_file.exists():
        preferred = "mp3" if mode == "audio" else "mp4"
        final_file = _find_output_file(job_dir, preferred_ext=preferred)

    if not final_file or not final_file.exists():
        raise UserFacingError(
            "Download finished, but the output file could not be located.",
            500,
        )

    return final_file.resolve()
