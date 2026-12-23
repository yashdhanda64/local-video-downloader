"""Localhost Flask server for the YouTube video downloader app."""

from __future__ import annotations

import json
import os
import shutil
import threading
import time
import uuid
from pathlib import Path
from typing import Any

from flask import (
    Flask,
    Response,
    jsonify,
    render_template,
    request,
    send_file,
    stream_with_context,
)

from downloader import (
    DownloadCancelledError,
    UserFacingError,
    detect_environment,
    fetch_video_info,
    format_bytes,
    run_download,
    validate_youtube_url,
)

BASE_DIR = Path(__file__).resolve().parent
DOWNLOADS_DIR = BASE_DIR / "downloads"
DOWNLOADS_DIR.mkdir(parents=True, exist_ok=True)

HOST = "127.0.0.1"
PORT = int(os.environ.get("PORT", "5000"))

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 1024 * 64  # 64 KB JSON payloads max

# Thread-safe in-memory job registry
jobs_lock = threading.Lock()
jobs: dict[str, dict[str, Any]] = {}


def _cleanup_old_jobs(max_age_seconds: int = 3600) -> None:
    """Best-effort cleanup for stale finished/errored jobs and temp dirs."""
    now = time.time()
    to_remove: list[str] = []
    with jobs_lock:
        for jid, job in jobs.items():
            if job["status"] in {"completed", "error", "cancelled"}:
                if now - job["updated_at"] > max_age_seconds:
                    to_remove.append(jid)
        for jid in to_remove:
            jobs.pop(jid, None)

    for jid in to_remove:
        job_dir = DOWNLOADS_DIR / jid
        if job_dir.exists() and job_dir.resolve().is_relative_to(DOWNLOADS_DIR.resolve()):
            shutil.rmtree(job_dir, ignore_errors=True)


def _update_job(job_id: str, updates: dict[str, Any]) -> None:
    with jobs_lock:
        job = jobs.get(job_id)
        if not job:
            return
        job.update(updates)
        job["updated_at"] = time.time()


def _get_job_snapshot(job_id: str) -> dict[str, Any] | None:
    with jobs_lock:
        job = jobs.get(job_id)
        if not job:
            return None
        return {
            "job_id": job_id,
            "status": job["status"],
            "stage": job["stage"],
            "percent": job["percent"],
            "speed": job["speed"],
            "eta": job["eta"],
            "size_text": job["size_text"],
            "filename": job["filename"],
            "filesize": job["filesize"],
            "error": job["error"],
        }


def _is_cancelled(job_id: str) -> bool:
    with jobs_lock:
        job = jobs.get(job_id)
        return bool(job and job.get("cancel_requested"))


def _worker(job_id: str, url: str, mode: str, height: int | str | None) -> None:
    job_dir = DOWNLOADS_DIR / job_id

    def on_update(data: dict[str, Any]) -> None:
        if _is_cancelled(job_id):
            return
        _update_job(job_id, data)

    try:
        output_path = run_download(
            url=url,
            mode=mode,
            height=height,
            job_dir=job_dir,
            on_update=on_update,
            is_cancelled=lambda: _is_cancelled(job_id),
        )
        size = output_path.stat().st_size
        _update_job(
            job_id,
            {
                "status": "completed",
                "stage": "Ready to save!",
                "percent": 100.0,
                "speed": None,
                "eta": None,
                "size_text": format_bytes(size) or "",
                "filename": output_path.name,
                "filesize": size,
                "filepath": str(output_path),
                "error": None,
            },
        )
    except DownloadCancelledError:
        _update_job(
            job_id,
            {
                "status": "cancelled",
                "stage": "Cancelled",
                "speed": None,
                "eta": None,
                "error": "Download cancelled.",
            },
        )
        shutil.rmtree(job_dir, ignore_errors=True)
    except UserFacingError as exc:
        _update_job(
            job_id,
            {
                "status": "error",
                "stage": "Failed",
                "speed": None,
                "eta": None,
                "error": exc.message,
            },
        )
        shutil.rmtree(job_dir, ignore_errors=True)
    except Exception:
        _update_job(
            job_id,
            {
                "status": "error",
                "stage": "Failed",
                "speed": None,
                "eta": None,
                "error": "An unexpected error occurred during download.",
            },
        )
        shutil.rmtree(job_dir, ignore_errors=True)


@app.after_request
def add_security_headers(response: Response) -> Response:
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


@app.route("/")
def index() -> str:
    return render_template("index.html")


@app.route("/api/status")
def api_status() -> Response:
    return jsonify(detect_environment())


@app.route("/api/info", methods=["POST"])
def api_info() -> tuple[Response, int] | Response:
    payload = request.get_json(silent=True) or {}
    raw_url = payload.get("url", "")
    if not isinstance(raw_url, str):
        return jsonify({"error": "Invalid URL format."}), 400

    try:
        info = fetch_video_info(raw_url)
        return jsonify(info)
    except UserFacingError as exc:
        return jsonify({"error": exc.message}), exc.status_code


@app.route("/api/download", methods=["POST"])
def api_download() -> tuple[Response, int] | Response:
    _cleanup_old_jobs()

    payload = request.get_json(silent=True) or {}
    raw_url = payload.get("url", "")
    mode = payload.get("mode", "video")
    height = payload.get("height")

    if not isinstance(raw_url, str):
        return jsonify({"error": "Invalid URL format."}), 400
    if mode not in {"video", "audio"}:
        return jsonify({"error": "Invalid download mode. Choose video or audio."}), 400

    if mode == "video" and height is not None and height != "best":
        if not str(height).isdigit() or not (144 <= int(height) <= 8640):
            return jsonify({"error": "Invalid resolution selected."}), 400
        height = int(height)

    try:
        url = validate_youtube_url(raw_url)
    except UserFacingError as exc:
        return jsonify({"error": exc.message}), exc.status_code

    job_id = uuid.uuid4().hex
    now = time.time()
    with jobs_lock:
        jobs[job_id] = {
            "status": "queued",
            "stage": "Starting download…",
            "percent": 0.0,
            "speed": None,
            "eta": None,
            "size_text": None,
            "filename": None,
            "filesize": None,
            "filepath": None,
            "error": None,
            "cancel_requested": False,
            "created_at": now,
            "updated_at": now,
        }

    thread = threading.Thread(
        target=_worker,
        args=(job_id, url, mode, height),
        daemon=True,
    )
    thread.start()

    return jsonify({"job_id": job_id}), 202


@app.route("/api/progress/<job_id>")
def api_progress(job_id: str) -> Response | tuple[Response, int]:
    if not job_id.isalnum():
        return jsonify({"error": "Invalid job ID."}), 400

    if _get_job_snapshot(job_id) is None:
        return jsonify({"error": "Download job not found."}), 404

    @stream_with_context
    def event_stream():
        last_payload: str | None = None
        while True:
            snapshot = _get_job_snapshot(job_id)
            if snapshot is None:
                break
            data = json.dumps(snapshot)
            if data != last_payload:
                yield f"data: {data}\n\n"
                last_payload = data
            if snapshot["status"] in {"completed", "error", "cancelled"}:
                break
            time.sleep(0.25)

    return Response(
        event_stream(),
        mimetype="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@app.route("/api/cancel/<job_id>", methods=["POST"])
def api_cancel(job_id: str) -> tuple[Response, int] | Response:
    if not job_id.isalnum():
        return jsonify({"error": "Invalid job ID."}), 400

    with jobs_lock:
        job = jobs.get(job_id)
        if not job:
            return jsonify({"error": "Download job not found."}), 404
        if job["status"] in {"completed", "error", "cancelled"}:
            return jsonify({"status": job["status"]})
        job["cancel_requested"] = True
        job["updated_at"] = time.time()

    return jsonify({"status": "cancelling"})


@app.route("/api/file/<job_id>")
def api_file(job_id: str) -> Response | tuple[Response, int]:
    if not job_id.isalnum():
        return jsonify({"error": "Invalid job ID."}), 400

    with jobs_lock:
        job = jobs.get(job_id)
        if not job:
            return jsonify({"error": "File not found."}), 404
        if job["status"] != "completed" or not job.get("filepath"):
            return jsonify({"error": "File is not ready for download."}), 409
        filepath = Path(job["filepath"]).resolve()
        filename = job.get("filename") or filepath.name

    if not filepath.is_relative_to(DOWNLOADS_DIR.resolve()) or not filepath.is_file():
        return jsonify({"error": "Downloaded file is no longer available."}), 404

    return send_file(
        filepath,
        as_attachment=True,
        download_name=filename,
    )


if __name__ == "__main__":
    print(f"Starting YT Local Downloader on http://{HOST}:{PORT} (localhost only)")
    app.run(host=HOST, port=PORT, debug=False, threaded=True)
