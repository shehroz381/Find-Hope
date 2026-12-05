// ==========================================================================
// CCTV Surveillance Hub & Real-time Laptop Webcam Biometric Scanner
// ==========================================================================

let activeCameraId = null;
let activeStreamUrl = null;
let isLaptopCameraActive = false;
let laptopStatusPollTimer = null;
let audioAlarmEnabled = true;
let activeMode = 'webcam'; // 'webcam' or 'network'
let alertAudioCtx = null;
let lastKnownMatchId = 0;
let networkAlertPollTimer = null;

function unlockAlertAudio() {
    try {
        const AudioCtx = window.AudioContext || window.webkitAudioContext;
        if (!AudioCtx) return null;
        if (!alertAudioCtx) {
            alertAudioCtx = new AudioCtx();
        }
        if (alertAudioCtx.state === 'suspended') {
            alertAudioCtx.resume().catch(() => {});
        }
        return alertAudioCtx;
    } catch (e) {
        return null;
    }
}

// Tactical Alert Beep Synthesizer (Browser Autoplay-Unlocked)
async function playTacticalAlarmSound() {
    if (!audioAlarmEnabled) return;
    try {
        const ctx = unlockAlertAudio();
        if (!ctx) return;
        if (ctx.state === 'suspended') {
            await ctx.resume();
        }

        const now = ctx.currentTime;
        const notes = [
            { start: 0.00, dur: 0.16, freq: 980 },
            { start: 0.20, dur: 0.16, freq: 1360 },
            { start: 0.40, dur: 0.22, freq: 980 }
        ];

        notes.forEach((n) => {
            const osc = ctx.createOscillator();
            const gain = ctx.createGain();
            osc.type = 'square';
            osc.frequency.setValueAtTime(n.freq, now + n.start);

            gain.gain.setValueAtTime(0.001, now + n.start);
            gain.gain.linearRampToValueAtTime(0.28, now + n.start + 0.015);
            gain.gain.exponentialRampToValueAtTime(0.001, now + n.start + n.dur);

            osc.connect(gain);
            gain.connect(ctx.destination);

            osc.start(now + n.start);
            osc.stop(now + n.start + n.dur + 0.02);
        });
    } catch (e) {
        console.warn("Audio synthesizer note:", e);
    }
}

function toggleAudioAlarm() {
    audioAlarmEnabled = !audioAlarmEnabled;
    const btn = document.getElementById('btnToggleAudio');
    if (audioAlarmEnabled) {
        unlockAlertAudio();
        playTacticalAlarmSound();
    }
    if (btn) {
        if (audioAlarmEnabled) {
            btn.className = 'btn btn-outline-primary btn-sm fw-semibold';
            btn.innerHTML = '<i class="fa-solid fa-volume-high me-1"></i> Alert Chime: <span id="audioStateText">ON</span>';
        } else {
            btn.className = 'btn btn-outline-secondary btn-sm fw-semibold';
            btn.innerHTML = '<i class="fa-solid fa-volume-xmark me-1"></i> Alert Chime: <span id="audioStateText">MUTED</span>';
        }
    }
}

function showWebcamError(msg) {
    const box = document.getElementById('webcamErrorAlert');
    if (!box) return;
    if (msg) {
        box.innerHTML = `<i class="fa-solid fa-triangle-exclamation me-1"></i> ${msg}`;
        box.classList.remove('d-none');
    } else {
        box.classList.add('d-none');
        box.textContent = '';
    }
}

async function releaseBackendLocalCameras() {
    try {
        await fetch('/cctv/release-local-cameras', { method: 'POST' });
    } catch (e) {
        console.warn("Release local camera note:", e);
    }
}

function disconnectNetworkFeed() {
    stopNetworkAlertPoller();
    const feed = document.getElementById('liveVideoFeed');
    const standby = document.getElementById('networkStreamStandby');
    if (feed) {
        feed.src = '';
        feed.classList.add('d-none');
    }
    if (standby) standby.classList.remove('d-none');
}

function switchMode(mode) {
    activeMode = mode;
    if (mode === 'network') {
        startNetworkAlertPoller();
        // Automatically connect default network camera if none connected yet
        const feed = document.getElementById('liveVideoFeed');
        if (feed && (!feed.getAttribute('src') || feed.getAttribute('src') === '')) {
            const defId = activeCameraId || feed.getAttribute('data-default-cam-id');
            if (defId) {
                const btn = document.getElementById(`cam-item-${defId}`);
                if (btn) {
                    btn.click();
                } else {
                    connectStreamUrl(`/cctv/stream/${defId}`, defId);
                }
            }
        }
    } else if (mode === 'webcam') {
        disconnectNetworkFeed();
        syncLaptopCameraOnLoad();
    }
}

// ==========================================================================
// CAMERA DEVICE ENUMERATION & PERSISTENT LAPTOP CAMERA CONTROLLER
// ==========================================================================

async function refreshCameraDevices() {
    const select = document.getElementById('webcamDeviceSelect');
    if (!select) return;

    try {
        const res = await fetch('/cctv/cameras/local-devices');
        const data = await res.json();
        if (!data || !data.success || !Array.isArray(data.devices)) return;

        const prevVal = select.value;
        select.innerHTML = '';
        data.devices.forEach((dev) => {
            const opt = document.createElement('option');
            opt.value = String(dev.index);
            opt.textContent = dev.name || `Camera Device #${dev.index}`;
            select.appendChild(opt);
        });

        if (prevVal && [...select.options].some(o => o.value === prevVal)) {
            select.value = prevVal;
        } else if (select.options.length > 0) {
            select.value = select.options[0].value;
        }
    } catch (e) {
        console.warn("Could not load local camera devices:", e);
    }
}

function setLaptopCameraUIActive(statusData) {
    isLaptopCameraActive = true;
    const standby = document.getElementById('webcamStandby');
    const feedImg = document.getElementById('laptopStreamFeed');
    const btnStart = document.getElementById('btnStartWebcam');
    const btnStop = document.getElementById('btnStopWebcam');
    const statusBadge = document.getElementById('webcamStatusBadge');
    const hudScan = document.getElementById('hudScanStatus');
    const teleStatus = document.getElementById('telemetryStatus');
    const activeLoc = document.getElementById('activeWebcamLocation');
    const locInput = document.getElementById('webcamLocationTag');
    const deviceSelect = document.getElementById('webcamDeviceSelect');

    if (standby) standby.classList.add('d-none');
    if (feedImg) {
        const baseStream = statusData.stream_url || '/cctv/laptop-camera/stream';
        const desiredPrefix = baseStream;
        if (!feedImg.getAttribute('src') || !feedImg.getAttribute('src').startsWith(desiredPrefix) || feedImg.classList.contains('d-none')) {
            feedImg.src = baseStream + '?_t=' + Date.now();
        }
        feedImg.classList.remove('d-none');
    }
    if (btnStart) btnStart.classList.add('d-none');
    if (btnStop) btnStop.classList.remove('d-none');

    if (statusBadge) {
        statusBadge.className = 'badge bg-success rounded-pill';
        statusBadge.innerHTML = '<span class="live-pulse-dot me-1"></span> CAMERA ACTIVE';
    }
    if (hudScan) {
        hudScan.className = 'text-success fw-bold';
        hudScan.textContent = 'PERSISTENT AI ACTIVE';
    }
    if (teleStatus) {
        teleStatus.className = 'text-success fw-bold';
        teleStatus.textContent = 'Active (Persistent)';
    }
    if (activeLoc && statusData.location_name) {
        activeLoc.textContent = statusData.location_name;
    }
    if (locInput && statusData.location_name && document.activeElement !== locInput) {
        locInput.value = statusData.location_name;
    }
    if (deviceSelect && statusData.device_index !== undefined && statusData.device_index !== null) {
        const idxStr = String(statusData.device_index);
        if ([...deviceSelect.options].some(o => o.value === idxStr)) {
            deviceSelect.value = idxStr;
        }
    }

    updateLaptopTelemetryDisplay(statusData);
    startNetworkAlertPoller();
    if (!laptopStatusPollTimer) {
        laptopStatusPollTimer = setInterval(pollLaptopTelemetry, 1400);
    }

    try {
        sessionStorage.setItem('fh_laptop_cam_active', '1');
        window.dispatchEvent(new CustomEvent('fh:camera-status-changed', { detail: { active: true, status: statusData } }));
    } catch (e) {}
}

function resetLaptopCameraUI() {
    isLaptopCameraActive = false;
    if (laptopStatusPollTimer) {
        clearInterval(laptopStatusPollTimer);
        laptopStatusPollTimer = null;
    }

    const feedImg = document.getElementById('laptopStreamFeed');
    if (feedImg) {
        feedImg.src = '';
        feedImg.classList.add('d-none');
    }

    const standby = document.getElementById('webcamStandby');
    const btnStart = document.getElementById('btnStartWebcam');
    const btnStop = document.getElementById('btnStopWebcam');
    const statusBadge = document.getElementById('webcamStatusBadge');
    const hudScan = document.getElementById('hudScanStatus');
    const teleStatus = document.getElementById('telemetryStatus');
    const hudFaceCount = document.getElementById('hudFaceCount');
    const teleFaceCount = document.getElementById('telemetryFaceCount');

    if (standby) standby.classList.remove('d-none');
    if (btnStart) btnStart.classList.remove('d-none');
    if (btnStop) btnStop.classList.add('d-none');
    if (statusBadge) {
        statusBadge.className = 'badge bg-secondary rounded-pill';
        statusBadge.textContent = 'Camera Inactive';
    }
    if (hudScan) {
        hudScan.className = 'text-info fw-bold';
        hudScan.textContent = 'STANDBY';
    }
    if (teleStatus) {
        teleStatus.className = 'text-secondary';
        teleStatus.textContent = 'Standby';
    }
    if (hudFaceCount) hudFaceCount.textContent = '0 DETECTED';
    if (teleFaceCount) teleFaceCount.textContent = '0';

    try {
        sessionStorage.removeItem('fh_laptop_cam_active');
        window.dispatchEvent(new CustomEvent('fh:camera-status-changed', { detail: { active: false } }));
    } catch (e) {}
}

function updateLaptopTelemetryDisplay(statusData) {
    if (!statusData) return;
    const faceCount = Number(statusData.faces_detected || 0);
    const scansRun = Number(statusData.scans_run || 0);
    const matchesDetected = Number(statusData.matches_detected || 0);

    const teleFace = document.getElementById('telemetryFaceCount');
    const hudFace = document.getElementById('hudFaceCount');
    const scanEl = document.getElementById('telemetryScanCount');
    const matchEl = document.getElementById('telemetryMatchCount');
    const resEl = document.getElementById('hudResolution');

    if (teleFace) teleFace.textContent = faceCount;
    if (hudFace) hudFace.textContent = `${faceCount} DETECTED`;
    if (scanEl) scanEl.textContent = scansRun;
    if (matchEl) matchEl.textContent = matchesDetected;
    if (resEl && statusData.resolution) resEl.textContent = statusData.resolution;
}

async function pollLaptopTelemetry() {
    if (!isLaptopCameraActive) return;
    try {
        const res = await fetch('/cctv/laptop-camera/status');
        const data = await res.json();
        if (!data || !data.active) {
            resetLaptopCameraUI();
            return;
        }
        updateLaptopTelemetryDisplay(data);
    } catch (e) {}
}

async function syncLaptopCameraOnLoad() {
    try {
        const res = await fetch('/cctv/laptop-camera/status');
        const data = await res.json();
        if (data && data.active) {
            setLaptopCameraUIActive(data);
        }
    } catch (e) {}
}

async function startLaptopCamera() {
    unlockAlertAudio();
    const btnStart = document.getElementById('btnStartWebcam');
    const deviceSelect = document.getElementById('webcamDeviceSelect');
    const locationTagEl = document.getElementById('webcamLocationTag');

    showWebcamError('');
    disconnectNetworkFeed();

    const deviceIndex = (deviceSelect && deviceSelect.value !== '') ? deviceSelect.value : '0';
    const locationTag = (locationTagEl && locationTagEl.value.trim()) ? locationTagEl.value.trim() : 'Mobile Command - Laptop Built-in Camera';

    const originalHtml = btnStart ? btnStart.innerHTML : '';
    if (btnStart) {
        btnStart.disabled = true;
        btnStart.innerHTML = '<i class="fa-solid fa-spinner fa-spin"></i><span>Activating Persistent Camera...</span>';
    }

    try {
        const res = await fetch('/cctv/laptop-camera/start', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ device_index: deviceIndex, location: locationTag })
        });
        const data = await res.json();
        if (!res.ok || !data.success) {
            showWebcamError(data.message || 'Could not open laptop camera.');
            return;
        }
        setLaptopCameraUIActive(data);
        refreshCameraDevices();
    } catch (err) {
        showWebcamError('Failed to start persistent camera monitoring: ' + err);
    } finally {
        if (btnStart) {
            btnStart.disabled = false;
            if (originalHtml) btnStart.innerHTML = originalHtml;
        }
    }
}

async function stopLaptopCamera() {
    try {
        await fetch('/cctv/laptop-camera/stop', { method: 'POST' });
    } catch (e) {
        console.warn("Stop laptop camera request note:", e);
    }
    resetLaptopCameraUI();
}

function showTargetAlertPopup(match, snapDataUrl) {
    const card = document.getElementById('targetAlertCard');
    if (!card) return;

    document.getElementById('alertPersonName').textContent = match.full_name;
    document.getElementById('alertCaseNumber').textContent = match.case_number;
    document.getElementById('alertMatchScore').textContent = `${match.confidence_percent} MATCH`;
    document.getElementById('alertLocation').textContent = match.location;
    document.getElementById('alertTime').textContent = match.detection_time || 'Just now';

    const snapImg = document.getElementById('alertLiveSnap');
    const liveCropSrc = match.crop_photo_url || match.frame_photo_url || snapDataUrl;
    if (snapImg && liveCropSrc) snapImg.src = liveCropSrc;

    const officialImg = document.getElementById('alertOfficialPhoto');
    if (officialImg && match.photo_url) officialImg.src = match.photo_url;

    card.classList.remove('d-none');
}

function dismissTargetAlert() {
    const card = document.getElementById('targetAlertCard');
    if (card) card.classList.add('d-none');
}

function prependDetectionToTable(match) {
    const tbody = document.getElementById('detectionsTableBody');
    const emptyRow = document.getElementById('noDetectionsRow');
    if (emptyRow) emptyRow.remove();

    if (!tbody) return;

    const cctvThumb = match.crop_photo_url || match.frame_photo_url || match.photo_url;
    const refThumb = match.photo_url || cctvThumb;
    const camCodeLabel = match.camera_code || 'CAM-LAPTOP-01';
    const srcLabel = match.source_label || 'Live Laptop Webcam';

    const row = document.createElement('tr');
    row.className = 'table-danger-subtle';
    row.innerHTML = `
      <td>
        <div class="d-flex align-items-center gap-2">
          <img src="${cctvThumb}" class="person-thumb border-danger" title="CCTV Captured Face" alt="Detected Face">
          <img src="${refThumb}" class="person-thumb border-primary" title="Registered Missing Person" alt="Registered Face">
        </div>
      </td>
      <td><span class="case-id-pill">${camCodeLabel}</span></td>
      <td><small class="fw-semibold">${match.location}</small></td>
      <td><small class="text-muted">${match.detection_time}</small></td>
      <td><span class="badge bg-danger">${srcLabel}</span></td>
      <td><span class="badge bg-light text-dark border">1</span></td>
      <td>
        <span class="badge bg-danger p-2">
          <i class="fa-solid fa-triangle-exclamation me-1"></i> ${match.confidence_percent} Match: ${match.full_name}
        </span>
      </td>
    `;
    tbody.prepend(row);

    const badge = document.getElementById('detectionCountBadge');
    if (badge) {
        const currentCount = parseInt(badge.textContent) || 0;
        badge.textContent = `${currentCount + 1} Detections`;
    }
}

async function initLatestMatchBaseline() {
    try {
        const res = await fetch('/api/face-recognition/results');
        const data = await res.json();
        if (data && data.success && Array.isArray(data.results) && data.results.length > 0) {
            lastKnownMatchId = Math.max(...data.results.map(r => Number(r.id || 0)));
            try {
                localStorage.setItem('fh_last_seen_match_id', String(lastKnownMatchId));
            } catch (e) {}
        }
    } catch (e) {}
}

async function pollNetworkAlerts() {
    if (!isLaptopCameraActive && activeMode !== 'network') return;
    try {
        const res = await fetch('/api/face-recognition/results');
        const data = await res.json();
        if (!data || !data.success || !Array.isArray(data.results)) return;

        const newer = data.results
            .filter(r => Number(r.id || 0) > lastKnownMatchId && Number(r.similarity_score || 0) >= 0.60)
            .sort((a, b) => Number(a.id) - Number(b.id));

        for (const r of newer) {
            lastKnownMatchId = Math.max(lastKnownMatchId, Number(r.id || 0));
            try {
                localStorage.setItem('fh_last_seen_match_id', String(lastKnownMatchId));
            } catch (e) {}
            const matchObj = {
                id: r.id,
                full_name: r.missing_person_name || 'Target',
                case_number: r.case_number || 'N/A',
                confidence_percent: r.similarity_percent || `${Math.round((r.similarity_score || 0) * 100)}%`,
                location: r.location || 'CCTV Node',
                detection_time: r.detection_timestamp || 'Just now',
                photo_url: r.missing_person_photo ? ('/' + String(r.missing_person_photo).replace(/^\/+/, '')) : '',
                crop_photo_url: r.detected_face_photo ? ('/' + String(r.detected_face_photo).replace(/^\/+/, '')) : '',
                frame_photo_url: r.detected_frame_photo ? ('/' + String(r.detected_frame_photo).replace(/^\/+/, '')) : '',
                camera_code: r.camera_code || 'CAM-LAPTOP-01',
                source_label: r.camera_code === 'CAM-LAPTOP-01' ? 'Laptop Camera' : 'Live CCTV Stream'
            };
            playTacticalAlarmSound();
            showTargetAlertPopup(matchObj, matchObj.crop_photo_url || matchObj.frame_photo_url);
            prependDetectionToTable(matchObj);
        }
    } catch (e) {}
}

function startNetworkAlertPoller() {
    if (networkAlertPollTimer) return;
    networkAlertPollTimer = setInterval(pollNetworkAlerts, 1800);
}

function stopNetworkAlertPoller() {
    if (networkAlertPollTimer) {
        clearInterval(networkAlertPollTimer);
        networkAlertPollTimer = null;
    }
}

// ==========================================================================
// NETWORK CCTV STREAM & CONNECT BY CAMERA ID CONTROLLER LOGIC
// ==========================================================================

function connectStreamUrl(streamUrl, cameraId) {
    unlockAlertAudio();
    activeCameraId = cameraId;
    activeStreamUrl = streamUrl;
    startNetworkAlertPoller();

    const feed = document.getElementById('liveVideoFeed');
    const standby = document.getElementById('networkStreamStandby');
    if (standby) standby.classList.add('d-none');
    if (feed) {
        feed.classList.remove('d-none');
        feed.src = streamUrl + (streamUrl.includes('?') ? '&' : '?') + '_t=' + Date.now();
    }
}

async function selectCamera(cameraId, cameraName, locationName, rtspUrl) {
    // If selecting local hardware camera 0 in Tab 2, update UI cleanly if laptop camera was running
    const isLocal = rtspUrl === '0' || String(rtspUrl).toLowerCase() === 'webcam';
    if (isLocal && isLaptopCameraActive) {
        await stopLaptopCamera();
    }

    const nameEl = document.getElementById('activeCamName');
    const locEl = document.getElementById('activeCamLocation');
    if (nameEl) nameEl.textContent = cameraName;
    if (locEl) locEl.textContent = locationName;

    connectStreamUrl(`/cctv/stream/${cameraId}`, cameraId);

    document.querySelectorAll('.camera-list-item').forEach(el => {
        el.classList.remove('active');
    });
    const selectedItem = document.getElementById(`cam-item-${cameraId}`);
    if (selectedItem) selectedItem.classList.add('active');
}

async function connectCameraById() {
    const input = document.getElementById('connectCameraIdInput');
    const feedback = document.getElementById('connectCameraFeedback');
    if (!input) return;

    const ident = input.value.trim();
    if (!ident) {
        if (feedback) {
            feedback.className = 'small mt-1 text-danger';
            feedback.textContent = 'Enter a Camera ID (e.g. 2), Code (e.g. CAM-TS-01), or USB Index (0, 1).';
            feedback.classList.remove('d-none');
        }
        return;
    }

    if (feedback) {
        feedback.className = 'small mt-1 text-primary';
        feedback.textContent = 'Connecting camera feed...';
        feedback.classList.remove('d-none');
    }

    try {
        const res = await fetch('/cctv/connect', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ camera_identifier: ident })
        });
        const data = await res.json();

        if (!data.success) {
            if (feedback) {
                feedback.className = 'small mt-1 text-danger';
                feedback.textContent = data.message || 'Camera connection failed.';
            }
            return;
        }

        if (data.is_local && isLaptopCameraActive) {
            await stopLaptopCamera();
        }

        const nameEl = document.getElementById('activeCamName');
        const locEl = document.getElementById('activeCamLocation');
        if (nameEl) nameEl.textContent = data.camera_name;
        if (locEl) locEl.textContent = data.location_name;

        document.querySelectorAll('.camera-list-item').forEach(el => el.classList.remove('active'));
        const listBtn = document.getElementById(`cam-item-${data.camera_id}`);
        if (listBtn) listBtn.classList.add('active');

        connectStreamUrl(data.stream_url, data.camera_id);

        if (feedback) {
            feedback.className = 'small mt-1 text-success fw-semibold';
            feedback.textContent = `Connected: ${data.camera_code}`;
        }
    } catch (err) {
        if (feedback) {
            feedback.className = 'small mt-1 text-danger';
            feedback.textContent = 'Connection error: ' + err;
        }
    }
}

function reconnectActiveStream() {
    if (activeStreamUrl) {
        connectStreamUrl(activeStreamUrl, activeCameraId);
    } else {
        const feed = document.getElementById('liveVideoFeed');
        const defId = feed ? feed.getAttribute('data-default-cam-id') : '';
        if (defId) {
            connectStreamUrl(`/cctv/stream/${defId}`, defId);
        }
    }
}

async function startCameraMonitoring(cameraId) {
    const id = cameraId || activeCameraId || 2;
    try {
        const res = await fetch('/api/cctv/start-monitoring', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ camera_id: id })
        });
        const data = await res.json();
        alert(data.message || 'Surveillance started.');
        location.reload();
    } catch (err) {
        alert('Failed to start monitoring: ' + err);
    }
}

async function stopCameraMonitoring(cameraId) {
    const id = cameraId || activeCameraId || 2;
    try {
        const res = await fetch('/api/cctv/stop-monitoring', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ camera_id: id })
        });
        const data = await res.json();
        alert(data.message || 'Surveillance stopped.');
        location.reload();
    } catch (err) {
        alert('Failed to stop monitoring: ' + err);
    }
}

// ==========================================================================
// INITIALIZATION, CLEANUP & RECORDED VIDEO UPLOAD
// ==========================================================================

function detachImageStreamsOnly() {
    // Only clear <img> MJPEG sockets on page navigation so Flask/Chrome never hangs;
    // backend persistent laptop camera stays ON until user clicks Deactivate Camera!
    const laptopFeed = document.getElementById('laptopStreamFeed');
    if (laptopFeed) laptopFeed.src = '';
    const netFeed = document.getElementById('liveVideoFeed');
    if (netFeed) netFeed.src = '';
}

window.addEventListener('beforeunload', detachImageStreamsOnly);
window.addEventListener('pagehide', detachImageStreamsOnly);

document.addEventListener('DOMContentLoaded', async () => {
    refreshCameraDevices();
    await initLatestMatchBaseline();
    await syncLaptopCameraOnLoad();
    document.addEventListener('click', unlockAlertAudio, { once: true });
    document.addEventListener('keydown', unlockAlertAudio, { once: true });

    const connectInput = document.getElementById('connectCameraIdInput');
    if (connectInput) {
        connectInput.addEventListener('keydown', (e) => {
            if (e.key === 'Enter') {
                e.preventDefault();
                connectCameraById();
            }
        });
    }

    const videoUploadForm = document.getElementById('videoUploadForm');
    if (videoUploadForm) {
        videoUploadForm.addEventListener('submit', async (e) => {
            e.preventDefault();
            const btn = document.getElementById('uploadVideoBtn');
            const progress = document.getElementById('videoProcessingProgress');
            const statusText = document.getElementById('videoProcessingStatus');

            btn.disabled = true;
            if (progress) progress.classList.remove('d-none');
            if (statusText) statusText.textContent = "Uploading video & running AI facial detection across frames...";

            const formData = new FormData(videoUploadForm);

            try {
                const res = await fetch('/api/cctv/upload-video', {
                    method: 'POST',
                    body: formData
                });
                const data = await res.json();
                if (data.success) {
                    alert(`Processing Complete!\n\nAnalyzed: ${data.processed_frames} frames\nDetections Found (>=60%): ${data.detections_found}`);
                    location.reload();
                } else {
                    alert('Video Processing Error: ' + data.message);
                }
            } catch (err) {
                alert('Upload failed: ' + err);
            } finally {
                btn.disabled = false;
                if (progress) progress.classList.add('d-none');
            }
        });
    }
});
