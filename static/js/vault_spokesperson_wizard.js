/*
 * Copyright 2026 Enterprise Architect
 *
 * Licensed under the Apache License, Version 2.0 (the "License");
 * you may not use this file except in compliance with the License.
 * You may obtain a copy of the License at
 *
 *     http://www.apache.org/licenses/LICENSE-2.0
 *
 * Unless required by applicable law or agreed to in writing, software
 * distributed under the License is distributed on an "AS IS" BASIS,
 * WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
 * See the License for the specific language governing permissions and
 * limitations under the License.
 */

/**
 * Role: Assets Vault Spokesperson Studio & Brand Media Vault Controller (`static/js/vault_spokesperson_wizard.js`).
 *
 * Purpose:
 *   Renders and drives the 4-step marketer self-recording and enrollment wizard inside
 *   `#assets-vault` (`#vault-spokesperson-studio`), handles browser `MediaRecorder` webcam
 *   + voice capture (20-28s calm teleprompter cadence) as well as clip or photo+audio upload,
 *   posts to `POST /api/studio/presenters/enroll-guided`, previews calibrated 1280x720 hero
 *   frames and 24 kHz mono voice references, lists enrolled Vault spokespersons with 1-click
 *   activation into Guided Studio and Pro Graph, and renders the Brand Media Vault tab.
 *
 * How It Is Used:
 *   Loaded via `<script defer src="/static/js/vault_spokesperson_wizard.js">` in `index.html`,
 *   mounts into `<section id="assets-vault">`, and synchronizes enrolled spokespersons with
 *   `window.StudioGraphState` (Guided Studio & Pro Graph).
 *   Strict DOM hygiene: 100% createElement/textContent, zero unsafe DOM sinks.
 */
(function () {
    'use strict';

    const TELEPROMPTER_TEXT =
        'Welcome to our product showcase. Today I am walking through how marketing teams turn a ' +
        'single campaign brief into studio-ready video ads in minutes. With locked framing, crisp ' +
        'voice clarity, and automated benchmark verification on every beat, every launch stays ' +
        'consistent, measurable, and ready for audiences across every channel.';

    const state = {
        activeVaultTab: 'spokesperson', // 'spokesperson' | 'media'
        activeStep: 1,                  // 1 | 2 | 3 | 4
        captureMode: 'webcam',          // 'webcam' | 'upload'
        presenters: [],
        lastCalibrated: null,
        mediaAssets: [],
        mediaFilter: 'all',
        mediaSearch: '',
        mediaStream: null,
        recorder: null,
        recordedChunks: [],
        recordedBlob: null,
        recordTimer: null,
        recordElapsedSec: 0,
        isEnrolling: false,
        mounted: false,
    };

    const refs = {};

    function el(tag, className, text) {
        const node = document.createElement(tag);
        if (className) node.className = className;
        if (text !== undefined && text !== null) node.textContent = String(text);
        return node;
    }

    function clearChildren(node) {
        while (node && node.firstChild) {
            node.removeChild(node.firstChild);
        }
    }

    function parsePronunciationHints(rawText) {
        const out = {};
        const lines = String(rawText || '').split(/[\n,;]+/);
        lines.forEach((line) => {
            const trimmed = line.trim();
            if (!trimmed) return;
            const eqIdx = trimmed.indexOf('=');
            if (eqIdx > 0) {
                const key = trimmed.slice(0, eqIdx).trim();
                const val = trimmed.slice(eqIdx + 1).trim();
                if (key && val) out[key] = val;
            }
        });
        return out;
    }

    function setBanner(node, message, kind) {
        if (!node) return;
        node.textContent = String(message || '');
        node.classList.remove('is-error', 'is-success', 'vsw-hidden');
        if (!message) {
            node.classList.add('vsw-hidden');
            return;
        }
        if (kind === 'error') node.classList.add('is-error');
        else if (kind === 'success') node.classList.add('is-success');
    }

    function stopWebcamCapture() {
        if (state.recordTimer) {
            clearInterval(state.recordTimer);
            state.recordTimer = null;
        }
        if (state.recorder && state.recorder.state === 'recording') {
            try {
                state.recorder.stop();
            } catch (_) {
                // Ignore stop race
            }
        }
        if (state.mediaStream) {
            state.mediaStream.getTracks().forEach((track) => {
                try {
                    track.stop();
                } catch (_) {
                    // Ignore stopped track
                }
            });
            state.mediaStream = null;
        }
        if (refs.videoPreview) {
            refs.videoPreview.srcObject = null;
        }
    }

    function updateTimerBadge() {
        if (!refs.timerBadge) return;
        const sec = state.recordElapsedSec;
        const secStr = sec < 10 ? ('0' + sec) : String(sec);
        refs.timerBadge.textContent = '00:' + secStr + ' / 00:24';
        refs.timerBadge.className = 'vsw-pill ' + (sec >= 20 && sec <= 28 ? 'vsw-pill-ok' : 'vsw-pill-info');
    }

    function setVaultSubtab(tabKey) {
        state.activeVaultTab = tabKey === 'media' ? 'media' : 'spokesperson';
        if (refs.tabSpokesperson) refs.tabSpokesperson.classList.toggle('active', state.activeVaultTab === 'spokesperson');
        if (refs.tabMedia) refs.tabMedia.classList.toggle('active', state.activeVaultTab === 'media');
        if (refs.spokespersonStudio) refs.spokespersonStudio.classList.toggle('vsw-hidden', state.activeVaultTab !== 'spokesperson');
        if (refs.mediaPanel) refs.mediaPanel.classList.toggle('vsw-hidden', state.activeVaultTab !== 'media');
        if (state.activeVaultTab === 'media' && state.mediaAssets.length === 0) {
            loadBrandMediaAssets();
        }
    }

    function setCaptureMode(mode) {
        state.captureMode = mode === 'upload' ? 'upload' : 'webcam';
        if (refs.modeWebcamBtn) refs.modeWebcamBtn.classList.toggle('active', state.captureMode === 'webcam');
        if (refs.modeUploadBtn) refs.modeUploadBtn.classList.toggle('active', state.captureMode === 'upload');
        if (refs.webcamBlock) refs.webcamBlock.classList.toggle('vsw-hidden', state.captureMode !== 'webcam');
        if (refs.uploadBlock) refs.uploadBlock.classList.toggle('vsw-hidden', state.captureMode !== 'upload');
        if (state.captureMode === 'upload') {
            stopWebcamCapture();
        }
    }

    function setWizardStep(stepNum) {
        const clamped = Math.max(1, Math.min(4, Number(stepNum) || 1));
        state.activeStep = clamped;
        [1, 2, 3, 4].forEach((n) => {
            const tab = refs['stepTab' + n];
            if (tab) {
                tab.classList.toggle('active', n === clamped);
                tab.setAttribute('aria-selected', n === clamped ? 'true' : 'false');
            }
        });
        if (refs.step1Panel) refs.step1Panel.classList.toggle('vsw-hidden', clamped !== 1);
        if (refs.step2Panel) refs.step2Panel.classList.toggle('vsw-hidden', clamped !== 2);
        if (refs.step3Panel) refs.step3Panel.classList.toggle('vsw-hidden', clamped !== 3);
        // Step 4 gallery remains visibly anchored below Steps 1-3, and highlighted when Step 4 selected
        if (refs.step4Panel) {
            refs.step4Panel.classList.toggle('is-focused', clamped === 4);
            if (clamped === 4 && typeof refs.step4Panel.scrollIntoView === 'function') {
                refs.step4Panel.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
            }
        }
    }

    function startWebcamRecording() {
        if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
            setBanner(
                refs.statusBanner,
                'Browser camera/mic capture is unavailable here. Switch to "Upload Clip or Photo + Audio" to enroll in seconds.',
                'error'
            );
            return;
        }
        stopWebcamCapture();
        state.recordedChunks = [];
        state.recordedBlob = null;
        state.recordElapsedSec = 0;
        updateTimerBadge();

        navigator.mediaDevices.getUserMedia({ video: { width: 1280, height: 720 }, audio: true })
            .then((stream) => {
                state.mediaStream = stream;
                if (refs.videoPreview) {
                    refs.videoPreview.srcObject = stream;
                    refs.videoPreview.muted = true;
                    refs.videoPreview.controls = false;
                    refs.videoPreview.play().catch(() => {});
                }
                const mimeOpts = {};
                if (typeof MediaRecorder !== 'undefined' && MediaRecorder.isTypeSupported) {
                    if (MediaRecorder.isTypeSupported('video/webm;codecs=vp9,opus')) {
                        mimeOpts.mimeType = 'video/webm;codecs=vp9,opus';
                    } else if (MediaRecorder.isTypeSupported('video/webm;codecs=vp8,opus')) {
                        mimeOpts.mimeType = 'video/webm;codecs=vp8,opus';
                    }
                }
                const rec = new MediaRecorder(stream, mimeOpts);
                state.recorder = rec;
                rec.ondataavailable = (ev) => {
                    if (ev.data && ev.data.size > 0) state.recordedChunks.push(ev.data);
                };
                rec.onstop = () => {
                    if (state.recordedChunks.length > 0) {
                        state.recordedBlob = new Blob(state.recordedChunks, {
                            type: rec.mimeType || 'video/webm',
                        });
                        if (refs.videoPreview) {
                            refs.videoPreview.srcObject = null;
                            refs.videoPreview.src = URL.createObjectURL(state.recordedBlob);
                            refs.videoPreview.muted = false;
                            refs.videoPreview.controls = true;
                        }
                        const sec = state.recordElapsedSec;
                        const qualityMsg = sec >= 20 && sec <= 28
                            ? ('Recorded ' + sec + 's (Ideal 20-28s window). Ready to calibrate.')
                            : ('Recorded ' + sec + 's clip. Click "Calibrate & Enroll Spokesperson" or Retake for 20-28s.');
                        setBanner(refs.statusBanner, qualityMsg, 'success');
                    }
                    stopWebcamCapture();
                    if (refs.startRecBtn) refs.startRecBtn.disabled = false;
                    if (refs.stopRecBtn) refs.stopRecBtn.disabled = true;
                    if (refs.retakeBtn) refs.retakeBtn.disabled = false;
                };
                rec.start(250);
                if (refs.startRecBtn) refs.startRecBtn.disabled = true;
                if (refs.stopRecBtn) refs.stopRecBtn.disabled = false;
                if (refs.retakeBtn) refs.retakeBtn.disabled = true;
                setBanner(
                    refs.statusBanner,
                    'Recording 1280x720 webcam + voice. Read the teleprompter calmly at 115-135 WPM (target 22-26s).',
                    'info'
                );

                state.recordTimer = setInterval(() => {
                    state.recordElapsedSec += 1;
                    updateTimerBadge();
                    if (state.recordElapsedSec >= 28 && state.recorder && state.recorder.state === 'recording') {
                        state.recorder.stop();
                    }
                }, 1000);
            })
            .catch((err) => {
                setBanner(
                    refs.statusBanner,
                    'Camera/microphone permission unavailable (' + err.message + '). Use Upload Clip or Photo + Audio instead.',
                    'error'
                );
            });
    }

    function stopWebcamRecording() {
        if (state.recorder && state.recorder.state === 'recording') {
            state.recorder.stop();
        } else {
            stopWebcamCapture();
        }
    }

    function retakeRecording() {
        stopWebcamCapture();
        state.recordedChunks = [];
        state.recordedBlob = null;
        state.recordElapsedSec = 0;
        updateTimerBadge();
        if (refs.videoPreview) {
            refs.videoPreview.removeAttribute('src');
            refs.videoPreview.load();
        }
        setBanner(refs.statusBanner, 'Recording cleared. Press Start Recording when ready.', 'info');
    }

    function activateSpokespersonInMode(presenterId, targetMode) {
        const st = window.StudioGraphState;
        if (st && typeof st.setBrief === 'function') {
            st.setBrief({ presenter_id: presenterId || '' });
        }
        if (typeof window.setStudioViewMode === 'function') {
            window.setStudioViewMode(targetMode === 'graph' ? 'graph' : 'guided');
        }
        if (targetMode === 'guided' && typeof window.setGuidedStep === 'function') {
            window.setGuidedStep(1);
        } else if (targetMode === 'graph' && window.ProGraphDag && typeof window.ProGraphDag.selectNode === 'function') {
            window.ProGraphDag.selectNode('node_brief');
        }
    }

    function renderCalibrationPreview(profile) {
        const host = refs.step3Content;
        if (!host) return;
        clearChildren(host);

        if (!profile) {
            host.appendChild(
                el('div', 'vsw-status-banner', 'Complete Step 1 & Step 2 (or click Preview on a saved spokesperson below) to inspect the calibrated 1280x720 Hero Frame and 24 kHz Voice Reference.')
            );
            return;
        }

        const grid = el('div', 'vsw-preview-grid');

        const left = el('div', 'vsw-field');
        left.appendChild(el('span', 'vsw-label', 'Calibrated 1280x720 Front-Facing Hero Frame'));
        const img = document.createElement('img');
        img.className = 'vsw-hero-preview-img';
        img.id = 'vsw-calibrated-hero-img';
        img.src = (profile.hero_image_url || profile.portrait_url || '') + '?t=' + Date.now();
        img.alt = (profile.display_name || profile.name || 'Spokesperson') + ' hero frame';
        left.appendChild(img);
        grid.appendChild(left);

        const right = el('div', 'vsw-field');
        right.appendChild(el('strong', 'vsw-card-name', profile.display_name || profile.name || profile.presenter_id));
        right.appendChild(el('span', 'vsw-card-role', (profile.role || 'Team Spokesperson') + ' · Posture: ' + (profile.posture || 'seated')));

        const vr = profile.voice_readiness || {};
        const durSec = typeof profile.voice_duration_sec === 'number' ? profile.voice_duration_sec.toFixed(1) : '0.0';
        const rmsTxt = typeof vr.active_rms_dbfs === 'number' ? (vr.active_rms_dbfs.toFixed(1) + ' dBFS') : '24 kHz Mono';
        const tierTxt = vr.ideal_20_28s ? 'Ideal 20-28s Cadence' : (durSec + 's Sample');

        const checklist = el('div', 'vsw-badges-row');
        checklist.appendChild(el('span', 'vsw-pill vsw-pill-ok', 'Hero Frame Locked (1280x720)'));
        checklist.appendChild(el('span', 'vsw-pill vsw-pill-ok', '24 kHz Mono Voice Ref (' + durSec + 's · ' + rmsTxt + ')'));
        checklist.appendChild(el('span', 'vsw-pill vsw-pill-ok', 'Consent Verified'));
        checklist.appendChild(el('span', vr.ideal_20_28s ? 'vsw-pill vsw-pill-ok' : 'vsw-pill vsw-pill-info', tierTxt));
        if (profile.eyewear_enabled) {
            checklist.appendChild(el('span', 'vsw-pill vsw-pill-info', 'Eyewear Geometry Guard: On'));
        }
        right.appendChild(checklist);

        const audioLabel = el('span', 'vsw-label', 'Extracted 24 kHz Voice Reference Playback');
        right.appendChild(audioLabel);
        const audio = document.createElement('audio');
        audio.className = 'vsw-audio-player';
        audio.id = 'vsw-calibrated-voice-audio';
        audio.controls = true;
        audio.preload = 'metadata';
        audio.src = (profile.voice_ref_url || ('/api/studio/presenters/' + encodeURIComponent(profile.presenter_id) + '/voice')) + '?t=' + Date.now();
        right.appendChild(audio);

        const actRow = el('div', 'vsw-actions-row');
        const btnGuided = el('button', 'vsw-btn-primary', 'Use in Guided Studio');
        btnGuided.type = 'button';
        btnGuided.addEventListener('click', () => activateSpokespersonInMode(profile.presenter_id, 'guided'));
        actRow.appendChild(btnGuided);

        const btnGraph = el('button', 'vsw-btn-secondary', 'Use in Pro Graph');
        btnGraph.type = 'button';
        btnGraph.addEventListener('click', () => activateSpokespersonInMode(profile.presenter_id, 'graph'));
        actRow.appendChild(btnGraph);

        right.appendChild(actRow);
        grid.appendChild(right);
        host.appendChild(grid);
    }

    function renderSavedSpokespersonsGallery() {
        const grid = refs.savedGalleryGrid;
        if (!grid) return;
        clearChildren(grid);

        if (refs.galleryCountPill) {
            refs.galleryCountPill.textContent = state.presenters.length + ' Enrolled';
        }

        if (!state.presenters || state.presenters.length === 0) {
            grid.appendChild(el('div', 'vsw-status-banner', 'No enrolled team spokespersons yet. Record or upload a 20-28s sample above.'));
            return;
        }

        const activePid = (window.StudioGraphState && window.StudioGraphState.getBrief)
            ? (window.StudioGraphState.getBrief().presenter_id || '')
            : '';

        state.presenters.forEach((p) => {
            const pid = String(p.presenter_id || '');
            const displayName = String(p.display_name || p.name || pid);
            const card = el('div', 'vsw-spokesperson-card' + (pid === activePid ? ' is-active' : ''));

            const thumb = document.createElement('img');
            thumb.className = 'vsw-card-thumb';
            thumb.src = p.hero_image_url || p.portrait_url || ('/api/studio/presenters/' + encodeURIComponent(pid) + '/portrait');
            thumb.alt = displayName;
            card.appendChild(thumb);

            card.appendChild(el('div', 'vsw-card-name', displayName));
            card.appendChild(el('div', 'vsw-card-role', p.role || 'Team Spokesperson'));

            const badges = el('div', 'vsw-badges-row');
            const durText = typeof p.voice_duration_sec === 'number' ? (p.voice_duration_sec.toFixed(1) + 's 24kHz Voice') : '24kHz Voice';
            badges.appendChild(el('span', 'vsw-pill vsw-pill-ok', durText));
            if (p.explainer_calibrated) {
                badges.appendChild(el('span', 'vsw-pill vsw-pill-info', 'Calibrated'));
            }
            if (pid === activePid) {
                badges.appendChild(el('span', 'vsw-pill vsw-pill-ok', 'Active in Studio'));
            }
            card.appendChild(badges);

            const actions = el('div', 'vsw-actions-row');
            const useGuided = el('button', 'vsw-btn-primary', 'Use in Guided Studio');
            useGuided.type = 'button';
            useGuided.addEventListener('click', () => activateSpokespersonInMode(pid, 'guided'));
            actions.appendChild(useGuided);

            const useGraph = el('button', 'vsw-btn-secondary', 'Use in Pro Graph');
            useGraph.type = 'button';
            useGraph.addEventListener('click', () => activateSpokespersonInMode(pid, 'graph'));
            actions.appendChild(useGraph);

            const prevBtn = el('button', 'vsw-btn-compact', 'Preview');
            prevBtn.type = 'button';
            prevBtn.addEventListener('click', () => {
                state.lastCalibrated = p;
                renderCalibrationPreview(p);
                setWizardStep(3);
            });
            actions.appendChild(prevBtn);

            card.appendChild(actions);
            grid.appendChild(card);
        });
    }

    async function loadPresenters() {
        try {
            const resp = await fetch('/api/studio/presenters', { credentials: 'same-origin' });
            if (!resp.ok) throw new Error('HTTP ' + resp.status);
            const data = await resp.json();
            state.presenters = Array.isArray(data.presenters) ? data.presenters : [];
            renderSavedSpokespersonsGallery();
            if (!state.lastCalibrated && state.presenters.length > 0) {
                renderCalibrationPreview(state.presenters[0]);
            }
            if (window.StudioGraphState && typeof window.StudioGraphState.refreshPresenters === 'function') {
                window.StudioGraphState.refreshPresenters(state.presenters);
            }
        } catch (err) {
            setBanner(refs.statusBanner, 'Could not load enrolled spokespersons: ' + err.message, 'error');
        }
    }

    async function submitGuidedEnrollment() {
        if (state.isEnrolling) return;
        const displayName = refs.inputName ? refs.inputName.value.trim() : '';
        const roleVal = refs.inputRole ? refs.inputRole.value.trim() : 'Team Spokesperson';
        const postureVal = refs.inputPosture ? refs.inputPosture.value : 'seated';
        const eyewearChecked = Boolean(refs.inputEyewear && refs.inputEyewear.checked);
        const consentChecked = Boolean(refs.inputConsent && refs.inputConsent.checked);
        const overridesObj = parsePronunciationHints(refs.inputPronunciation ? refs.inputPronunciation.value : '');

        if (!displayName) {
            setWizardStep(1);
            setBanner(refs.statusBanner, 'Enter your Display Name in Step 1 before enrolling.', 'error');
            return;
        }
        if (!consentChecked) {
            setWizardStep(1);
            setBanner(refs.statusBanner, 'Explicit voice and likeness consent confirmation is required in Step 1.', 'error');
            return;
        }

        const upVid = refs.uploadVideo && refs.uploadVideo.files && refs.uploadVideo.files[0];
        const upPhoto = refs.uploadPhoto && refs.uploadPhoto.files && refs.uploadPhoto.files[0];
        const upAudio = refs.uploadAudio && refs.uploadAudio.files && refs.uploadAudio.files[0];

        const form = new FormData();
        form.append('display_name', displayName);
        form.append('role', roleVal || 'Team Spokesperson');
        form.append('posture', postureVal || 'seated');
        form.append('eyewear_enabled', eyewearChecked ? 'true' : 'false');
        form.append('pronunciation_overrides_json', JSON.stringify(overridesObj));
        form.append('consent_confirmed', 'true');

        if (state.captureMode === 'webcam' && state.recordedBlob) {
            form.append('media_file', state.recordedBlob, 'webcam_spokesperson.webm');
            form.append('source_label', 'vault_webcam_recording');
        } else if (upVid) {
            form.append('media_file', upVid, upVid.name);
            form.append('source_label', 'vault_uploaded_video');
        } else if (upPhoto && upAudio) {
            form.append('photo', upPhoto, upPhoto.name);
            form.append('audio', upAudio, upAudio.name);
            form.append('source_label', 'vault_photo_plus_audio');
        } else if (state.recordedBlob) {
            form.append('media_file', state.recordedBlob, 'webcam_spokesperson.webm');
            form.append('source_label', 'vault_webcam_recording');
        } else {
            setWizardStep(2);
            setBanner(
                refs.statusBanner,
                'Record a webcam clip OR upload a video (.webm/.mp4) or photo + audio sample in Step 2.',
                'error'
            );
            return;
        }

        state.isEnrolling = true;
        if (refs.enrollBtnWebcam) refs.enrollBtnWebcam.disabled = true;
        if (refs.enrollBtnUpload) refs.enrollBtnUpload.disabled = true;
        setBanner(
            refs.statusBanner,
            'Calibrating 1280x720 sharp front-facing Hero Frame and 24 kHz mono Voice Reference...',
            'info'
        );

        try {
            const resp = await fetch('/api/studio/presenters/enroll-guided', {
                method: 'POST',
                body: form,
                credentials: 'same-origin',
            });
            const data = await resp.json();
            if (!resp.ok) {
                throw new Error(data.detail || ('HTTP ' + resp.status));
            }
            const prof = data.presenter || null;
            state.lastCalibrated = prof;
            renderCalibrationPreview(prof);
            await loadPresenters();
            setWizardStep(3);
            setBanner(
                refs.statusBanner,
                'Spokesperson "' + ((prof && prof.display_name) || displayName) + '" calibrated and saved to Assets Vault.',
                'success'
            );
        } catch (err) {
            setBanner(refs.statusBanner, 'Calibration failed: ' + err.message, 'error');
        } finally {
            state.isEnrolling = false;
            if (refs.enrollBtnWebcam) refs.enrollBtnWebcam.disabled = false;
            if (refs.enrollBtnUpload) refs.enrollBtnUpload.disabled = false;
        }
    }

    function renderBrandMediaGrid() {
        const grid = refs.mediaGrid;
        if (!grid) return;
        clearChildren(grid);

        let items = state.mediaAssets.slice();
        if (state.mediaFilter !== 'all') {
            items = items.filter((a) => a.type === state.mediaFilter);
        }
        if (state.mediaSearch) {
            const q = state.mediaSearch.toLowerCase();
            items = items.filter((a) =>
                String(a.title || '').toLowerCase().includes(q) ||
                String(a.category || '').toLowerCase().includes(q) ||
                String(a.file_path || '').toLowerCase().includes(q)
            );
        }

        if (items.length === 0) {
            grid.appendChild(el('div', 'vsw-status-banner', 'No brand media assets matched this filter.'));
            return;
        }

        items.slice(0, 36).forEach((item) => {
            const card = el('div', 'vsw-media-card');
            if (item.type === 'image' && item.file_path) {
                const img = document.createElement('img');
                img.className = 'vsw-media-thumb';
                img.src = item.file_path;
                img.alt = item.title || 'Brand image';
                img.loading = 'lazy';
                card.appendChild(img);
            } else if (item.type === 'video' && item.file_path) {
                const vid = document.createElement('video');
                vid.className = 'vsw-media-thumb';
                vid.src = item.file_path;
                vid.muted = true;
                vid.controls = true;
                vid.preload = 'metadata';
                card.appendChild(vid);
            } else if (item.type === 'audio' && item.file_path) {
                const aud = document.createElement('audio');
                aud.className = 'vsw-audio-player';
                aud.src = item.file_path;
                aud.controls = true;
                aud.preload = 'metadata';
                card.appendChild(aud);
            }
            card.appendChild(el('div', 'vsw-card-name', item.title || item.id || 'Vault Asset'));
            card.appendChild(el('div', 'vsw-card-role', (item.type || 'asset') + ' · ' + (item.category || 'vault')));
            grid.appendChild(card);
        });
    }

    async function loadBrandMediaAssets() {
        try {
            const resp = await fetch('/api/studio/assets', { credentials: 'same-origin' });
            if (!resp.ok) throw new Error('HTTP ' + resp.status);
            const data = await resp.json();
            const all = (data.assets && Array.isArray(data.assets.all)) ? data.assets.all : [];
            state.mediaAssets = all;
            if (refs.mediaCountPill) {
                refs.mediaCountPill.textContent = all.length + ' Assets';
            }
            renderBrandMediaGrid();
        } catch (err) {
            if (refs.mediaGrid) {
                clearChildren(refs.mediaGrid);
                refs.mediaGrid.appendChild(el('div', 'vsw-status-banner is-error', 'Could not load brand media vault: ' + err.message));
            }
        }
    }

    function buildVaultDom() {
        const root = document.getElementById('assets-vault');
        if (!root || state.mounted) return;
        state.mounted = true;
        clearChildren(root);

        const container = el('div', 'vsw-container');

        // Hero Bar
        const hero = el('div', 'vsw-hero-bar');
        const heroCopy = el('div', 'vsw-hero-copy');
        heroCopy.appendChild(el('h2', 'vsw-hero-title', 'Assets Vault & Spokesperson Studio'));
        heroCopy.appendChild(
            el('p', 'vsw-hero-sub', 'Enroll yourself once with a 20-28s voice & hero calibration to appear as the lip-synced presenter in Guided Studio and Pro Graph.')
        );
        hero.appendChild(heroCopy);

        const heroActions = el('div', 'vsw-actions-row');
        const subTabs = el('div', 'vsw-subtab-bar');
        subTabs.setAttribute('role', 'tablist');
        subTabs.setAttribute('aria-label', 'Assets Vault Sections');

        const tabSpokes = el('button', 'vsw-subtab-btn active', 'Record Yourself (Spokesperson Studio)');
        tabSpokes.type = 'button';
        tabSpokes.id = 'vsw-tab-spokesperson';
        tabSpokes.addEventListener('click', () => setVaultSubtab('spokesperson'));
        refs.tabSpokesperson = tabSpokes;
        subTabs.appendChild(tabSpokes);

        const tabMedia = el('button', 'vsw-subtab-btn', 'Brand Media Vault');
        tabMedia.type = 'button';
        tabMedia.id = 'vsw-tab-media';
        tabMedia.addEventListener('click', () => setVaultSubtab('media'));
        refs.tabMedia = tabMedia;
        subTabs.appendChild(tabMedia);

        heroActions.appendChild(subTabs);

        const legacyBtn = el('button', 'vsw-btn-secondary', 'Open Legacy Commercial Studio');
        legacyBtn.type = 'button';
        legacyBtn.id = 'vsw-btn-open-legacy-studio';
        legacyBtn.addEventListener('click', () => {
            if (typeof window.openPresenterStudioModal === 'function') {
                window.openPresenterStudioModal();
            }
        });
        heroActions.appendChild(legacyBtn);
        hero.appendChild(heroActions);
        container.appendChild(hero);

        // Status Banner
        const statusBanner = el('div', 'vsw-status-banner vsw-hidden', '');
        statusBanner.id = 'vsw-status-banner';
        statusBanner.setAttribute('role', 'status');
        refs.statusBanner = statusBanner;
        container.appendChild(statusBanner);

        // Primary Section: #vault-spokesperson-studio
        const studio = el('div', 'vsw-container');
        studio.id = 'vault-spokesperson-studio';
        refs.spokespersonStudio = studio;

        // 4-Step Progress Stepper
        const stepper = el('div', 'vsw-stepper');
        stepper.setAttribute('role', 'tablist');
        stepper.setAttribute('aria-label', 'Spokesperson Enrollment Steps');
        [
            [1, 'Step 1', 'Identity & Consent', 'Profile, posture, and consent'],
            [2, 'Step 2', 'Record or Upload', '20-28s webcam + teleprompter'],
            [3, 'Step 3', 'Calibration & Preview', '1280x720 hero & 24 kHz voice'],
            [4, 'Step 4', 'Saved Spokespersons', 'Activate in Studio or Pro Graph'],
        ].forEach((row) => {
            const btn = el('button', 'vsw-step-tab' + (row[0] === 1 ? ' active' : ''));
            btn.type = 'button';
            btn.id = 'vsw-step-tab-' + row[0];
            btn.setAttribute('role', 'tab');
            btn.setAttribute('aria-selected', row[0] === 1 ? 'true' : 'false');
            btn.appendChild(el('span', 'vsw-step-num', row[1]));
            btn.appendChild(el('span', 'vsw-step-title', row[2]));
            btn.appendChild(el('span', 'vsw-step-sub', row[3]));
            btn.addEventListener('click', () => setWizardStep(row[0]));
            refs['stepTab' + row[0]] = btn;
            stepper.appendChild(btn);
        });
        studio.appendChild(stepper);

        // STEP 1 PANEL: Identity, Consent & Profile
        const step1 = el('div', 'vsw-card');
        step1.id = 'vsw-step-1';
        refs.step1Panel = step1;

        const s1Head = el('div', 'vsw-card-head');
        const s1Copy = el('div', '');
        s1Copy.appendChild(el('h3', 'vsw-section-title', 'Step 1: Identity, Consent & Profile'));
        s1Copy.appendChild(el('p', 'vsw-section-hint', '100% user-agnostic profile. Nothing about appearance is assumed unless you opt in.'));
        s1Head.appendChild(s1Copy);
        step1.appendChild(s1Head);

        const formGrid = el('div', 'vsw-form-grid');

        const fName = el('div', 'vsw-field');
        const lName = el('label', 'vsw-label', 'Display Name');
        lName.setAttribute('for', 'vsw-input-name');
        fName.appendChild(lName);
        const iName = el('input', 'vsw-input');
        iName.id = 'vsw-input-name';
        iName.type = 'text';
        iName.placeholder = 'e.g., Alex Rivera';
        refs.inputName = iName;
        fName.appendChild(iName);
        formGrid.appendChild(fName);

        const fRole = el('div', 'vsw-field');
        const lRole = el('label', 'vsw-label', 'Role / Title');
        lRole.setAttribute('for', 'vsw-input-role');
        fRole.appendChild(lRole);
        const iRole = el('input', 'vsw-input');
        iRole.id = 'vsw-input-role';
        iRole.type = 'text';
        iRole.placeholder = 'e.g., Product Marketing Lead';
        refs.inputRole = iRole;
        fRole.appendChild(iRole);
        formGrid.appendChild(fRole);

        const fPosture = el('div', 'vsw-field');
        const lPosture = el('label', 'vsw-label', 'Presenting Posture');
        lPosture.setAttribute('for', 'vsw-input-posture');
        fPosture.appendChild(lPosture);
        const iPosture = el('select', 'vsw-select');
        iPosture.id = 'vsw-input-posture';
        [['seated', 'Seated (Desk / Studio Chair)'], ['standing', 'Standing (Studio Frame)']].forEach((pair) => {
            const opt = document.createElement('option');
            opt.value = pair[0];
            opt.textContent = pair[1];
            iPosture.appendChild(opt);
        });
        refs.inputPosture = iPosture;
        fPosture.appendChild(iPosture);
        formGrid.appendChild(fPosture);

        const fEyewear = el('div', 'vsw-field');
        fEyewear.appendChild(el('span', 'vsw-label', 'Optional Accessory Guard'));
        const eyeLabel = el('label', 'vsw-checkbox-row');
        const eyeChk = document.createElement('input');
        eyeChk.type = 'checkbox';
        eyeChk.id = 'vsw-input-eyewear';
        eyeChk.checked = false;
        refs.inputEyewear = eyeChk;
        eyeLabel.appendChild(eyeChk);
        eyeLabel.appendChild(el('span', '', 'Presenter wears eyeglasses in this recording (Off by default)'));
        fEyewear.appendChild(eyeLabel);
        formGrid.appendChild(fEyewear);

        const fPron = el('div', 'vsw-field vsw-field-full');
        const lPron = el('label', 'vsw-label', 'Optional Inline Pronunciation Hints (Term=Phonetic, one per line)');
        lPron.setAttribute('for', 'vsw-input-pronunciation');
        fPron.appendChild(lPron);
        const iPron = el('textarea', 'vsw-textarea');
        iPron.id = 'vsw-input-pronunciation';
        iPron.placeholder = 'BrandName=Brand-Name';
        refs.inputPronunciation = iPron;
        fPron.appendChild(iPron);
        formGrid.appendChild(fPron);

        const fConsent = el('div', 'vsw-field vsw-field-full');
        const consentLabel = el('label', 'vsw-checkbox-row is-consent');
        const consentChk = document.createElement('input');
        consentChk.type = 'checkbox';
        consentChk.id = 'vsw-input-consent';
        consentChk.checked = false;
        refs.inputConsent = consentChk;
        consentLabel.appendChild(consentChk);
        consentLabel.appendChild(
            el('span', '', 'Explicit Likeness & Voice Consent (Required): I authorize AI Marketing Studio to calibrate my recorded likeness and 24 kHz voice reference for synthetic campaign presenter video generation.')
        );
        fConsent.appendChild(consentLabel);
        formGrid.appendChild(fConsent);

        step1.appendChild(formGrid);

        const s1Act = el('div', 'vsw-actions-row');
        const btnToStep2 = el('button', 'vsw-btn-primary', 'Next: Record or Upload (20-28s)');
        btnToStep2.type = 'button';
        btnToStep2.id = 'vsw-btn-next-step2';
        btnToStep2.addEventListener('click', () => {
            if (!iName.value.trim()) {
                setBanner(refs.statusBanner, 'Enter a Display Name before continuing.', 'error');
                return;
            }
            if (!consentChk.checked) {
                setBanner(refs.statusBanner, 'Confirm Explicit Likeness & Voice Consent before continuing.', 'error');
                return;
            }
            setBanner(refs.statusBanner, '', '');
            setWizardStep(2);
        });
        s1Act.appendChild(btnToStep2);
        step1.appendChild(s1Act);
        studio.appendChild(step1);

        // STEP 2 PANEL: Record Webcam + Voice (20-28s) OR Upload Clip
        const step2 = el('div', 'vsw-card vsw-hidden');
        step2.id = 'vsw-step-2';
        refs.step2Panel = step2;

        const s2Head = el('div', 'vsw-card-head');
        const s2Copy = el('div', '');
        s2Copy.appendChild(el('h3', 'vsw-section-title', 'Step 2: Record Webcam + Voice (20-28s) or Upload'));
        s2Copy.appendChild(el('p', 'vsw-section-hint', 'Calm solo presenting cadence (115-135 WPM) produces natural 1.0x voice cloning and rock-solid lip-sync.'));
        s2Head.appendChild(s2Copy);

        const capModeBar = el('div', 'vsw-subtab-bar');
        const btnModeCam = el('button', 'vsw-subtab-btn active', 'Live Webcam + Mic');
        btnModeCam.type = 'button';
        btnModeCam.id = 'vsw-capture-webcam-btn';
        btnModeCam.addEventListener('click', () => setCaptureMode('webcam'));
        refs.modeWebcamBtn = btnModeCam;
        capModeBar.appendChild(btnModeCam);

        const btnModeUp = el('button', 'vsw-subtab-btn', 'Upload Clip or Photo + Audio');
        btnModeUp.type = 'button';
        btnModeUp.id = 'vsw-capture-upload-btn';
        btnModeUp.addEventListener('click', () => setCaptureMode('upload'));
        refs.modeUploadBtn = btnModeUp;
        capModeBar.appendChild(btnModeUp);
        s2Head.appendChild(capModeBar);
        step2.appendChild(s2Head);

        // Webcam capture grid
        const camBlock = el('div', 'vsw-capture-grid');
        camBlock.id = 'vsw-webcam-block';
        refs.webcamBlock = camBlock;

        const camLeft = el('div', 'vsw-field');
        const previewVid = document.createElement('video');
        previewVid.className = 'vsw-video-stage';
        previewVid.id = 'vsw-preview-video';
        previewVid.playsInline = true;
        previewVid.muted = true;
        refs.videoPreview = previewVid;
        camLeft.appendChild(previewVid);

        const camControls = el('div', 'vsw-actions-row');
        const startBtn = el('button', 'vsw-btn-primary', 'Start Recording');
        startBtn.type = 'button';
        startBtn.id = 'vsw-btn-start-rec';
        startBtn.addEventListener('click', startWebcamRecording);
        refs.startRecBtn = startBtn;
        camControls.appendChild(startBtn);

        const stopBtn = el('button', 'vsw-btn-danger', 'Stop Recording');
        stopBtn.type = 'button';
        stopBtn.id = 'vsw-btn-stop-rec';
        stopBtn.disabled = true;
        stopBtn.addEventListener('click', stopWebcamRecording);
        refs.stopRecBtn = stopBtn;
        camControls.appendChild(stopBtn);

        const retakeBtn = el('button', 'vsw-btn-secondary', 'Retake');
        retakeBtn.type = 'button';
        retakeBtn.id = 'vsw-btn-retake';
        retakeBtn.disabled = true;
        retakeBtn.addEventListener('click', retakeRecording);
        refs.retakeBtn = retakeBtn;
        camControls.appendChild(retakeBtn);

        camLeft.appendChild(camControls);
        camBlock.appendChild(camLeft);

        const teleCard = el('div', 'vsw-teleprompter');
        teleCard.id = 'vsw-teleprompter-card';
        const teleBadges = el('div', 'vsw-badges-row');
        const timerBadge = el('span', 'vsw-pill vsw-pill-info', '00:00 / 00:24');
        timerBadge.id = 'vsw-record-timer';
        refs.timerBadge = timerBadge;
        teleBadges.appendChild(timerBadge);
        teleBadges.appendChild(el('span', 'vsw-pill vsw-pill-ok', '115-135 WPM Target'));
        teleBadges.appendChild(el('span', 'vsw-pill', '1280x720 · 24 kHz Mono'));
        teleCard.appendChild(teleBadges);
        teleCard.appendChild(el('span', 'vsw-label', 'Teleprompter Script (~50 words · 22-26s calm delivery)'));
        teleCard.appendChild(el('p', 'vsw-teleprompter-copy', TELEPROMPTER_TEXT));
        teleCard.appendChild(
            el('p', 'vsw-section-hint', 'Look directly into the lens, keep shoulders relaxed and hands down at the start and end for a crisp locked hero frame.')
        );

        const camEnrollRow = el('div', 'vsw-actions-row');
        const backBtn1 = el('button', 'vsw-btn-secondary', 'Back to Step 1');
        backBtn1.type = 'button';
        backBtn1.addEventListener('click', () => setWizardStep(1));
        camEnrollRow.appendChild(backBtn1);

        const enrollBtnCam = el('button', 'vsw-btn-primary', 'Calibrate & Enroll Spokesperson');
        enrollBtnCam.type = 'button';
        enrollBtnCam.id = 'vsw-btn-enroll-webcam';
        enrollBtnCam.addEventListener('click', submitGuidedEnrollment);
        refs.enrollBtnWebcam = enrollBtnCam;
        camEnrollRow.appendChild(enrollBtnCam);
        teleCard.appendChild(camEnrollRow);

        camBlock.appendChild(teleCard);
        step2.appendChild(camBlock);

        // Upload fallback block
        const upWrap = el('div', 'vsw-field vsw-hidden');
        upWrap.id = 'vsw-upload-block';
        refs.uploadBlock = upWrap;

        const upGrid = el('div', 'vsw-upload-box');

        const upVidCard = el('div', 'vsw-upload-card');
        upVidCard.appendChild(el('strong', 'vsw-card-name', 'Option A: Upload Video Clip (.webm / .mp4)'));
        upVidCard.appendChild(el('p', 'vsw-section-hint', 'Single 10-28s front-facing clip extracts both your 1280x720 Hero Frame and 24 kHz Voice Reference automatically.'));
        const upVidInput = document.createElement('input');
        upVidInput.type = 'file';
        upVidInput.id = 'vsw-upload-video';
        upVidInput.className = 'vsw-file-input';
        upVidInput.accept = 'video/webm,video/mp4,video/quicktime,.webm,.mp4,.mov';
        refs.uploadVideo = upVidInput;
        upVidCard.appendChild(upVidInput);
        upGrid.appendChild(upVidCard);

        const upPairCard = el('div', 'vsw-upload-card');
        upPairCard.appendChild(el('strong', 'vsw-card-name', 'Option B: Upload Photo + Voice Sample'));
        upPairCard.appendChild(el('span', 'vsw-label', 'Front-Facing Portrait (.jpg / .png)'));
        const upPhotoInput = document.createElement('input');
        upPhotoInput.type = 'file';
        upPhotoInput.id = 'vsw-upload-photo';
        upPhotoInput.className = 'vsw-file-input';
        upPhotoInput.accept = 'image/jpeg,image/png,image/webp,.jpg,.jpeg,.png';
        refs.uploadPhoto = upPhotoInput;
        upPairCard.appendChild(upPhotoInput);

        upPairCard.appendChild(el('span', 'vsw-label', 'Voice Sample (.wav / .mp3, 20-28s ideal)'));
        const upAudioInput = document.createElement('input');
        upAudioInput.type = 'file';
        upAudioInput.id = 'vsw-upload-audio';
        upAudioInput.className = 'vsw-file-input';
        upAudioInput.accept = 'audio/wav,audio/mpeg,audio/mp4,audio/ogg,audio/webm,.wav,.mp3,.m4a';
        refs.uploadAudio = upAudioInput;
        upPairCard.appendChild(upAudioInput);
        upGrid.appendChild(upPairCard);

        upWrap.appendChild(upGrid);

        const upActRow = el('div', 'vsw-actions-row');
        const backBtn2 = el('button', 'vsw-btn-secondary', 'Back to Step 1');
        backBtn2.type = 'button';
        backBtn2.addEventListener('click', () => setWizardStep(1));
        upActRow.appendChild(backBtn2);

        const enrollBtnUp = el('button', 'vsw-btn-primary', 'Calibrate & Enroll Spokesperson');
        enrollBtnUp.type = 'button';
        enrollBtnUp.id = 'vsw-btn-enroll-upload';
        enrollBtnUp.addEventListener('click', submitGuidedEnrollment);
        refs.enrollBtnUpload = enrollBtnUp;
        upActRow.appendChild(enrollBtnUp);
        upWrap.appendChild(upActRow);
        step2.appendChild(upWrap);

        studio.appendChild(step2);

        // STEP 3 PANEL: Calibration & Preview
        const step3 = el('div', 'vsw-card vsw-hidden');
        step3.id = 'vsw-step-3';
        refs.step3Panel = step3;

        const s3Head = el('div', 'vsw-card-head');
        const s3Copy = el('div', '');
        s3Copy.appendChild(el('h3', 'vsw-section-title', 'Step 3: Explainer-Grade Calibration & Preview'));
        s3Copy.appendChild(el('p', 'vsw-section-hint', 'Verify your locked 1280x720 Hero Frame, 24 kHz Mono Voice Reference, and readiness checks before activating.'));
        s3Head.appendChild(s3Copy);
        const btnNewEnroll = el('button', 'vsw-btn-secondary', '+ Enroll Another Spokesperson');
        btnNewEnroll.type = 'button';
        btnNewEnroll.addEventListener('click', () => setWizardStep(1));
        s3Head.appendChild(btnNewEnroll);
        step3.appendChild(s3Head);

        const s3Body = el('div', '');
        s3Body.id = 'vsw-step3-content';
        refs.step3Content = s3Body;
        step3.appendChild(s3Body);
        studio.appendChild(step3);

        // STEP 4 PANEL: Saved Vault Spokespersons Gallery (always visible below active step)
        const step4 = el('div', 'vsw-card');
        step4.id = 'vsw-saved-gallery';
        refs.step4Panel = step4;

        const s4Head = el('div', 'vsw-card-head');
        const s4Copy = el('div', '');
        const s4TitleRow = el('div', 'vsw-actions-row');
        s4TitleRow.appendChild(el('h3', 'vsw-section-title', 'Step 4: Saved Vault Spokespersons'));
        const countPill = el('span', 'vsw-pill vsw-pill-info', '0 Enrolled');
        countPill.id = 'vsw-gallery-count';
        refs.galleryCountPill = countPill;
        s4TitleRow.appendChild(countPill);
        s4Copy.appendChild(s4TitleRow);
        s4Copy.appendChild(el('p', 'vsw-section-hint', 'Click any enrolled team member to activate them across Guided Studio and Pro Graph talking beats.'));
        s4Head.appendChild(s4Copy);

        const refreshBtn = el('button', 'vsw-btn-compact', 'Refresh Vault');
        refreshBtn.type = 'button';
        refreshBtn.addEventListener('click', loadPresenters);
        s4Head.appendChild(refreshBtn);
        step4.appendChild(s4Head);

        const galleryGrid = el('div', 'vsw-gallery-grid');
        galleryGrid.id = 'vsw-saved-gallery-grid';
        refs.savedGalleryGrid = galleryGrid;
        step4.appendChild(galleryGrid);
        studio.appendChild(step4);

        container.appendChild(studio);

        // Secondary Tab: Brand Media Vault Panel
        const mediaPanel = el('div', 'vsw-card vsw-hidden');
        mediaPanel.id = 'vault-brand-media-panel';
        refs.mediaPanel = mediaPanel;

        const mHead = el('div', 'vsw-card-head');
        const mCopy = el('div', '');
        const mTitleRow = el('div', 'vsw-actions-row');
        mTitleRow.appendChild(el('h3', 'vsw-section-title', 'Brand Media Vault'));
        const mCount = el('span', 'vsw-pill vsw-pill-info', '0 Assets');
        refs.mediaCountPill = mCount;
        mTitleRow.appendChild(mCount);
        mCopy.appendChild(mTitleRow);
        mCopy.appendChild(el('p', 'vsw-section-hint', 'Logos, product keyframes, reference videos, and voiceover tracks stored in the workspace.'));
        mHead.appendChild(mCopy);

        const mTools = el('div', 'vsw-actions-row');
        ['all', 'image', 'video', 'audio'].forEach((tKey) => {
            const labelMap = { all: 'All', image: 'Images', video: 'Videos', audio: 'Audio' };
            const fBtn = el('button', 'vsw-btn-compact' + (tKey === 'all' ? ' active' : ''), labelMap[tKey]);
            fBtn.type = 'button';
            fBtn.addEventListener('click', () => {
                state.mediaFilter = tKey;
                mTools.querySelectorAll('button.vsw-btn-compact').forEach((b) => b.classList.remove('active'));
                fBtn.classList.add('active');
                renderBrandMediaGrid();
            });
            mTools.appendChild(fBtn);
        });
        const mSearch = el('input', 'vsw-input');
        mSearch.type = 'text';
        mSearch.placeholder = 'Filter brand assets...';
        mSearch.style.width = '200px';
        mSearch.addEventListener('input', (ev) => {
            state.mediaSearch = ev.target.value || '';
            renderBrandMediaGrid();
        });
        mTools.appendChild(mSearch);
        mHead.appendChild(mTools);
        mediaPanel.appendChild(mHead);

        const mGrid = el('div', 'vsw-media-grid');
        mGrid.id = 'vsw-brand-media-grid';
        refs.mediaGrid = mGrid;
        mediaPanel.appendChild(mGrid);
        container.appendChild(mediaPanel);

        root.appendChild(container);
        renderCalibrationPreview(null);
    }

    function onActivate() {
        buildVaultDom();
        loadPresenters();
    }

    function initVaultSpokespersonWizard() {
        buildVaultDom();
        if (window.StudioGraphState && typeof window.StudioGraphState.subscribe === 'function') {
            window.StudioGraphState.subscribe((reason) => {
                if (reason === 'brief' || reason === 'presenters') {
                    renderSavedSpokespersonsGallery();
                }
            });
        }
        loadPresenters();
    }

    window.VaultSpokespersonWizard = {
        onActivate: onActivate,
        setStep: setWizardStep,
        setVaultSubtab: setVaultSubtab,
        reloadPresenters: loadPresenters,
        getPresenters: function () { return state.presenters.slice(); },
    };

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', initVaultSpokespersonWizard);
    } else {
        initVaultSpokespersonWizard();
    }
})();
