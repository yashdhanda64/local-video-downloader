# YT Local Downloader

A clean, localhost-only web app for downloading YouTube videos (MP4) or audio only (MP3) using **Python**, **Flask**, **yt-dlp**, and **FFmpeg**.

> **Important Notice**
> This app runs strictly on `127.0.0.1` (localhost) and is intended **only for videos you own or have explicit permission to download**. Always follow YouTube's Terms of Service and applicable copyright laws.

## Features

- Paste a YouTube URL and click **Fetch** to inspect title, channel, thumbnail, duration, view count, and available resolutions
- Download your chosen resolution, merging best video + best audio with **FFmpeg** into an **MP4** container where possible
- **Audio only (MP3)** extraction (192 kbps via FFmpeg)
- Live progress bar with percentage, download speed, transferred size, and ETA (Server-Sent Events)
- Clear error messages for invalid URLs, private, removed, age-restricted, members-only, or geo-blocked videos
- Responsive dark UI built with vanilla HTML, CSS, and JavaScript
- Localhost-only binding (`127.0.0.1:5000`)

---

## Windows Setup

### 1. Install Python (3.10+)

Download Python from [python.org/downloads](https://www.python.org/downloads/) or install via `winget`:

```powershell
winget install --id Python.Python.3.13 -e
```

During manual installation, make sure to check **"Add python.exe to PATH"**.

Verify:

```powershell
python --version
```

### 2. Install FFmpeg

FFmpeg is required to merge video + audio streams into MP4 and convert audio to MP3.

```powershell
winget install --id Gyan.FFmpeg -e
```

Restart your terminal after installing, then verify:

```powershell
ffmpeg -version
```

### 3. Install Deno (Recommended by yt-dlp)

Modern `yt-dlp` uses a JavaScript runtime (Deno by default) to solve YouTube player challenges reliably.

```powershell
winget install --id DenoLand.Deno -e
```

Or using PowerShell:

```powershell
irm https://deno.land/install.ps1 | iex
```

Restart your terminal after installing, then verify:

```powershell
deno --version
```

*(Note: If Deno is not installed, this app automatically falls back to Node.js if `node` is available in your `PATH`, though Deno is the recommended runtime for `yt-dlp`.)*

### 4. Set Up the Project

Open PowerShell inside the project folder (`d:\YTDOWNLOAD`):

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

If PowerShell blocks script activation, run once:

```powershell
Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser
```

Or skip activation and run directly with `.\.venv\Scripts\python.exe`.

---

## Running the App

### Quick Start (Windows Batch Files)

Double-click the batch files in the project root (works even if the folder path contains spaces):

- **`start.bat`** — Starts `app.py` using `.venv\Scripts\python.exe` in a minimized window, waits until `http://127.0.0.1:5000` is ready, and opens it in your default browser. If the server is already running, it simply opens the browser.
- **`stop.bat`** — Finds the process listening on port `5000`, confirms it is running this project's `app.py`, and terminates it along with its child processes. Shows a clear message if the server is not running or if another app owns port `5000`.

### Manual Start (PowerShell)

With the virtual environment activated:

```powershell
python app.py
```

Or without activating:

```powershell
.\.venv\Scripts\python.exe app.py
```

Open your browser to:

**http://127.0.0.1:5000**

Downloaded files are stored inside `downloads/<job-id>/` and can be saved straight from your browser via the **Save File** button when finished.

### Optional Environment Variables

- `PORT` — change the local port when running manually (default: `5000`). Example: `$env:PORT=5050; python app.py` *(Note: `start.bat` and `stop.bat` use port `5000`.)*

---

## Keeping yt-dlp Up to Date

YouTube changes its player frequently. If downloads suddenly stop working, update `yt-dlp`:

```powershell
.\.venv\Scripts\python.exe -m pip install --upgrade "yt-dlp[default]"
```

---

## Project Structure

```text
YTDOWNLOAD/
├── app.py                  # Flask server, API routes, SSE progress stream
├── downloader.py           # yt-dlp metadata, format selection, error mapping
├── requirements.txt        # Python dependencies
├── README.md               # Windows setup & usage guide
├── templates/
│   └── index.html          # Main UI template
├── static/
│   ├── css/styles.css      # Responsive dark theme styles
│   └── js/app.js           # Client-side logic & live progress updates
└── downloads/              # Downloaded output files (created automatically)
```
