(() => {
  "use strict";

  const state = {
    videoInfo: null,
    mode: "video",
    selectedHeight: "best",
    activeJobId: null,
    eventSource: null,
    isDownloading: false,
  };

  const els = {
    badgeFfmpeg: document.getElementById("badgeFfmpeg"),
    badgeJs: document.getElementById("badgeJs"),
    badgeLocal: document.getElementById("badgeLocal"),
    systemWarning: document.getElementById("systemWarning"),

    fetchForm: document.getElementById("fetchForm"),
    urlInput: document.getElementById("urlInput"),
    clearUrlBtn: document.getElementById("clearUrlBtn"),
    fetchBtn: document.getElementById("fetchBtn"),
    fetchError: document.getElementById("fetchError"),
    fetchErrorText: document.getElementById("fetchErrorText"),

    resultCard: document.getElementById("resultCard"),
    videoThumb: document.getElementById("videoThumb"),
    videoDuration: document.getElementById("videoDuration"),
    videoTitle: document.getElementById("videoTitle"),
    videoChannel: document.getElementById("videoChannel"),
    videoViews: document.getElementById("videoViews"),
    videoId: document.getElementById("videoId"),

    modeVideoBtn: document.getElementById("modeVideoBtn"),
    modeAudioBtn: document.getElementById("modeAudioBtn"),
    videoOptionsPanel: document.getElementById("videoOptionsPanel"),
    audioOptionsPanel: document.getElementById("audioOptionsPanel"),
    resolutionGrid: document.getElementById("resolutionGrid"),
    audioEstSize: document.getElementById("audioEstSize"),

    downloadBtn: document.getElementById("downloadBtn"),
    downloadBtnLabel: document.getElementById("downloadBtnLabel"),
    cancelBtn: document.getElementById("cancelBtn"),

    progressPanel: document.getElementById("progressPanel"),
    progressStage: document.getElementById("progressStage"),
    progressPercent: document.getElementById("progressPercent"),
    progressBar: document.getElementById("progressBar"),
    progressFill: document.getElementById("progressFill"),
    progressSpeed: document.getElementById("progressSpeed"),
    progressSize: document.getElementById("progressSize"),
    progressEta: document.getElementById("progressEta"),

    downloadError: document.getElementById("downloadError"),
    downloadErrorText: document.getElementById("downloadErrorText"),
    downloadSuccess: document.getElementById("downloadSuccess"),
    completedFilename: document.getElementById("completedFilename"),
    saveFileLink: document.getElementById("saveFileLink"),
  };

  function formatViews(views) {
    if (views === null || views === undefined || Number.isNaN(Number(views))) {
      return "";
    }
    const n = Number(views);
    if (n >= 1_000_000_000) return `${(n / 1_000_000_000).toFixed(1)}B views`;
    if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(1)}M views`;
    if (n >= 1_000) return `${(n / 1_000).toFixed(1)}K views`;
    return `${n.toLocaleString()} views`;
  }

  function showError(boxEl, textEl, message) {
    textEl.textContent = message;
    boxEl.classList.remove("hidden");
  }

  function hideError(boxEl) {
    boxEl.classList.add("hidden");
  }

  function setFetchLoading(loading) {
    els.fetchBtn.disabled = loading;
    const label = els.fetchBtn.querySelector(".btn-label");
    const spinner = els.fetchBtn.querySelector(".spinner");
    label.textContent = loading ? "Fetching…" : "Fetch";
    spinner.classList.toggle("hidden", !loading);
  }

  function setDownloadControlsBusy(busy) {
    state.isDownloading = busy;
    els.downloadBtn.disabled = busy;
    els.fetchBtn.disabled = busy;
    els.urlInput.disabled = busy;
    els.modeVideoBtn.disabled = busy;
    els.modeAudioBtn.disabled = busy;
    els.cancelBtn.classList.toggle("hidden", !busy);
    els.resolutionGrid.querySelectorAll("button").forEach((btn) => {
      btn.disabled = busy;
    });
  }

  function closeStream() {
    if (state.eventSource) {
      state.eventSource.close();
      state.eventSource = null;
    }
  }

  function resetProgressUI() {
    hideError(els.downloadError);
    els.downloadSuccess.classList.add("hidden");
    els.progressStage.textContent = "Preparing download…";
    els.progressPercent.textContent = "0%";
    els.progressBar.setAttribute("aria-valuenow", "0");
    els.progressFill.style.width = "0%";
    els.progressFill.classList.remove("indeterminate");
    els.progressSpeed.textContent = "Speed: —";
    els.progressSize.textContent = "—";
    els.progressEta.textContent = "ETA: —";
  }

  function setMode(mode) {
    state.mode = mode;
    const isVideo = mode === "video";
    els.modeVideoBtn.classList.toggle("active", isVideo);
    els.modeVideoBtn.setAttribute("aria-selected", String(isVideo));
    els.modeAudioBtn.classList.toggle("active", !isVideo);
    els.modeAudioBtn.setAttribute("aria-selected", String(!isVideo));
    els.videoOptionsPanel.classList.toggle("hidden", !isVideo);
    els.audioOptionsPanel.classList.toggle("hidden", isVideo);
    els.downloadBtnLabel.textContent = isVideo ? "Download MP4" : "Download MP3";
  }

  function renderResolutions(resolutions) {
    els.resolutionGrid.innerHTML = "";
    const options = Array.isArray(resolutions) ? resolutions : [];

    if (options.length === 0) {
      const btn = createResButton({
        height: "best",
        label: "Best available",
        tag: "Auto",
        size_formatted: "Auto size",
      }, true);
      els.resolutionGrid.appendChild(btn);
      state.selectedHeight = "best";
      return;
    }

    state.selectedHeight = options[0].height;
    options.forEach((opt, idx) => {
      const btn = createResButton(opt, idx === 0);
      els.resolutionGrid.appendChild(btn);
    });
  }

  function createResButton(opt, selected) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = `res-option${selected ? " selected" : ""}`;
    btn.setAttribute("role", "radio");
    btn.setAttribute("aria-checked", String(selected));
    btn.dataset.height = String(opt.height);

    const top = document.createElement("span");
    top.className = "res-label";
    top.textContent = opt.label;

    if (opt.badge) {
      const tag = document.createElement("span");
      tag.className = "res-tag";
      tag.textContent = opt.badge;
      top.appendChild(tag);
    }

    const sub = document.createElement("span");
    sub.className = "res-sub";
    const parts = [];
    if (opt.fps && opt.fps >= 50) parts.push(`${Math.round(opt.fps)}fps`);
    if (opt.size_formatted) parts.push(opt.size_formatted);
    sub.textContent = parts.length > 0 ? parts.join(" • ") : "Best match";

    btn.appendChild(top);
    btn.appendChild(sub);

    btn.addEventListener("click", () => {
      if (state.isDownloading) return;
      state.selectedHeight = opt.height;
      els.resolutionGrid.querySelectorAll(".res-option").forEach((el) => {
        const isSelected = el === btn;
        el.classList.toggle("selected", isSelected);
        el.setAttribute("aria-checked", String(isSelected));
      });
    });

    return btn;
  }

  function renderVideoInfo(info) {
    state.videoInfo = info;

    if (info.thumbnail && /^https?:\/\//i.test(info.thumbnail)) {
      els.videoThumb.src = info.thumbnail;
    } else {
      els.videoThumb.removeAttribute("src");
    }
    els.videoThumb.alt = info.title ? `Thumbnail for ${info.title}` : "Video thumbnail";

    els.videoDuration.textContent = info.duration_formatted || "—";
    els.videoTitle.textContent = info.title || "Untitled video";
    els.videoChannel.textContent = info.uploader || "Unknown channel";
    const viewsText = formatViews(info.view_count);
    els.videoViews.textContent = viewsText;
    els.videoViews.previousElementSibling.classList.toggle("hidden", !viewsText);
    els.videoId.textContent = info.id || "—";

    els.audioEstSize.textContent = info.audio_size_formatted
      ? `~${info.audio_size_formatted}`
      : "Size varies";

    renderResolutions(info.resolutions);
    els.progressPanel.classList.add("hidden");
    resetProgressUI();
    els.resultCard.classList.remove("hidden");
  }

  async function checkSystemStatus() {
    try {
      const res = await fetch("/api/status");
      if (!res.ok) return;
      const data = await res.json();

      if (data.ffmpeg_available) {
        els.badgeFfmpeg.textContent = "FFmpeg ready";
        els.badgeFfmpeg.className = "badge badge-ok";
      } else {
        els.badgeFfmpeg.textContent = "FFmpeg missing";
        els.badgeFfmpeg.className = "badge badge-warn";
      }

      if (data.js_runtime) {
        const label = data.js_runtime === "deno" ? "Deno ready" : `JS: ${data.js_runtime}`;
        els.badgeJs.textContent = label;
        els.badgeJs.className = "badge badge-ok";
      } else {
        els.badgeJs.textContent = "No JS runtime";
        els.badgeJs.className = "badge badge-warn";
      }

      els.badgeLocal.className = "badge badge-ok";

      const warnings = [];
      if (!data.ffmpeg_available) {
        warnings.push("FFmpeg was not found in PATH. Merging video+audio into MP4 and converting to MP3 require FFmpeg (see README.md).");
      }
      if (!data.js_runtime) {
        warnings.push("No JavaScript runtime (Deno or Node.js) was found. Some YouTube formats may fail to load — install Deno (see README.md).");
      }

      if (warnings.length > 0) {
        els.systemWarning.textContent = warnings.join(" ");
        els.systemWarning.classList.remove("hidden");
      }
    } catch {
      // Non-fatal status check error
    }
  }

  async function handleFetch(event) {
    event.preventDefault();
    const url = els.urlInput.value.trim();

    hideError(els.fetchError);

    if (!url) {
      showError(els.fetchError, els.fetchErrorText, "Please paste a YouTube video URL first.");
      els.urlInput.focus();
      return;
    }

    setFetchLoading(true);
    closeStream();

    try {
      const res = await fetch("/api/info", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ url }),
      });
      const data = await res.json().catch(() => ({}));

      if (!res.ok) {
        els.resultCard.classList.add("hidden");
        showError(
          els.fetchError,
          els.fetchErrorText,
          data.error || "Could not fetch video details. Please check the URL and try again."
        );
        return;
      }

      renderVideoInfo(data);
    } catch {
      showError(
        els.fetchError,
        els.fetchErrorText,
        "Unable to reach the local server. Make sure the Flask app is running."
      );
    } finally {
      setFetchLoading(false);
    }
  }

  function updateProgressUI(payload) {
    const pct = Math.max(0, Math.min(100, Number(payload.percent) || 0));
    els.progressStage.textContent = payload.stage || "Working…";
    els.progressPercent.textContent = `${pct.toFixed(1)}%`;
    els.progressBar.setAttribute("aria-valuenow", String(Math.round(pct)));

    const isProcessing = payload.status === "merging" || payload.status === "converting";
    els.progressFill.classList.toggle("indeterminate", isProcessing);
    if (!isProcessing) {
      els.progressFill.style.width = `${pct}%`;
    }

    els.progressSpeed.textContent = payload.speed ? `Speed: ${payload.speed}` : "Speed: —";
    els.progressSize.textContent = payload.size_text || "—";
    els.progressEta.textContent = payload.eta ? `ETA: ${payload.eta}` : "ETA: —";

    if (payload.status === "completed") {
      els.progressFill.classList.remove("indeterminate");
      els.progressFill.style.width = "100%";
      els.progressPercent.textContent = "100%";
      els.completedFilename.textContent = payload.filename || "Downloaded file";
      els.saveFileLink.href = `/api/file/${encodeURIComponent(state.activeJobId)}`;
      els.downloadSuccess.classList.remove("hidden");
      closeStream();
      setDownloadControlsBusy(false);
    } else if (payload.status === "error") {
      els.progressFill.classList.remove("indeterminate");
      showError(
        els.downloadError,
        els.downloadErrorText,
        payload.error || "The download failed."
      );
      closeStream();
      setDownloadControlsBusy(false);
    } else if (payload.status === "cancelled") {
      els.progressFill.classList.remove("indeterminate");
      showError(els.downloadError, els.downloadErrorText, "Download cancelled.");
      closeStream();
      setDownloadControlsBusy(false);
    }
  }

  async function handleDownload() {
    if (!state.videoInfo || state.isDownloading) return;

    resetProgressUI();
    els.progressPanel.classList.remove("hidden");
    setDownloadControlsBusy(true);

    try {
      const body = {
        url: state.videoInfo.webpage_url || els.urlInput.value.trim(),
        mode: state.mode,
        height: state.mode === "video" ? state.selectedHeight : null,
      };

      const res = await fetch("/api/download", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      const data = await res.json().catch(() => ({}));

      if (!res.ok || !data.job_id) {
        showError(
          els.downloadError,
          els.downloadErrorText,
          data.error || "Could not start the download."
        );
        setDownloadControlsBusy(false);
        return;
      }

      state.activeJobId = data.job_id;
      listenProgress(data.job_id);
    } catch {
      showError(
        els.downloadError,
        els.downloadErrorText,
        "Lost connection to the local server while starting the download."
      );
      setDownloadControlsBusy(false);
    }
  }

  function listenProgress(jobId) {
    closeStream();
    const es = new EventSource(`/api/progress/${encodeURIComponent(jobId)}`);
    state.eventSource = es;

    es.onmessage = (event) => {
      try {
        const payload = JSON.parse(event.data);
        updateProgressUI(payload);
      } catch {
        // Ignore malformed event chunk
      }
    };

    es.onerror = () => {
      if (state.isDownloading) {
        showError(
          els.downloadError,
          els.downloadErrorText,
          "Progress stream disconnected. Check the server terminal for details."
        );
        setDownloadControlsBusy(false);
      }
      closeStream();
    };
  }

  async function handleCancel() {
    if (!state.activeJobId || !state.isDownloading) return;
    els.cancelBtn.disabled = true;
    els.progressStage.textContent = "Cancelling…";
    try {
      await fetch(`/api/cancel/${encodeURIComponent(state.activeJobId)}`, {
        method: "POST",
      });
    } catch {
      // Stream handler will update state
    } finally {
      els.cancelBtn.disabled = false;
    }
  }

  // Event listeners
  els.fetchForm.addEventListener("submit", handleFetch);
  els.urlInput.addEventListener("input", () => {
    els.clearUrlBtn.classList.toggle("hidden", !els.urlInput.value);
  });
  els.clearUrlBtn.addEventListener("click", () => {
    els.urlInput.value = "";
    els.clearUrlBtn.classList.add("hidden");
    hideError(els.fetchError);
    els.urlInput.focus();
  });
  els.modeVideoBtn.addEventListener("click", () => setMode("video"));
  els.modeAudioBtn.addEventListener("click", () => setMode("audio"));
  els.downloadBtn.addEventListener("click", handleDownload);
  els.cancelBtn.addEventListener("click", handleCancel);

  checkSystemStatus();
})();
