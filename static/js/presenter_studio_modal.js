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

(function () {
    'use strict';

    var state = {
        activeTab: 'generate',
        presenters: [],
        engines: {},
        selectedPresenterId: 'brand_source_presenter',
        mediaStream: null,
        recorder: null,
        recordedChunks: [],
        recordedBlob: null,
        recordTimer: null,
        recordElapsedSec: 0,
        lastGeneratedResult: null,
        isGenerating: false,
        isSaving: false
    };

    var refs = {};

    function el(tag, className, textContent) {
        var node = document.createElement(tag);
        if (className) {
            node.className = className;
        }
        if (textContent !== undefined && textContent !== null) {
            node.textContent = String(textContent);
        }
        return node;
    }

    function clearChildren(node) {
        while (node && node.firstChild) {
            node.removeChild(node.firstChild);
        }
    }

    function apiFetch(url, options) {
        var opts = options || {};
        opts.credentials = opts.credentials || 'same-origin';
        return fetch(url, opts);
    }

    function setStatus(targetEl, message, isError) {
        if (!targetEl) return;
        targetEl.textContent = String(message || '');
        targetEl.classList.toggle('is-error', Boolean(isError));
    }

    function stopCameraStream() {
        if (state.recordTimer) {
            clearInterval(state.recordTimer);
            state.recordTimer = null;
        }
        if (state.recorder && state.recorder.state === 'recording') {
            try {
                state.recorder.stop();
            } catch (e) {}
        }
        if (state.mediaStream) {
            state.mediaStream.getTracks().forEach(function (t) {
                try {
                    t.stop();
                } catch (e) {}
            });
            state.mediaStream = null;
        }
        if (refs.enrollPreview) {
            refs.enrollPreview.srcObject = null;
        }
    }

    function switchTab(tabKey) {
        state.activeTab = tabKey === 'enroll' ? 'enroll' : 'generate';
        if (refs.tabEnrollBtn) {
            refs.tabEnrollBtn.classList.toggle('is-active', state.activeTab === 'enroll');
        }
        if (refs.tabGenerateBtn) {
            refs.tabGenerateBtn.classList.toggle('is-active', state.activeTab === 'generate');
        }
        if (refs.panelEnroll) {
            refs.panelEnroll.classList.toggle('is-active', state.activeTab === 'enroll');
        }
        if (refs.panelGenerate) {
            refs.panelGenerate.classList.toggle('is-active', state.activeTab === 'generate');
        }
    }

    function renderPresenterGallery() {
        var grid = refs.presenterGallery;
        if (!grid) return;
        clearChildren(grid);

        if (!state.presenters || state.presenters.length === 0) {
            grid.appendChild(el('div', 'ps-status-text', 'No consented team presenters found.'));
            return;
        }

        state.presenters.forEach(function (item) {
            var pid = String(item.presenter_id || '');
            var card = el('div', 'ps-presenter-card');
            card.setAttribute('role', 'button');
            card.setAttribute('tabindex', '0');
            if (pid === state.selectedPresenterId) {
                card.classList.add('is-selected');
            }

            var img = el('img', 'ps-presenter-thumb');
            img.src = item.portrait_url || ('/api/studio/presenters/' + encodeURIComponent(pid) + '/portrait');
            img.alt = item.name || pid;
            card.appendChild(img);

            card.appendChild(el('div', 'ps-presenter-name', item.name || pid));
            card.appendChild(el('div', 'ps-presenter-role', item.role || 'Team Presenter'));

            var durVal = typeof item.voice_duration_sec === 'number' ? item.voice_duration_sec.toFixed(1) + 's voice' : 'Ready';
            card.appendChild(el('div', 'ps-meta-tag', durVal));

            function selectThis() {
                state.selectedPresenterId = pid;
                renderPresenterGallery();
            }

            card.addEventListener('click', selectThis);
            card.addEventListener('keydown', function (ev) {
                if (ev.key === 'Enter' || ev.key === ' ') {
                    ev.preventDefault();
                    selectThis();
                }
            });
            grid.appendChild(card);
        });
    }

    function loadPresenters() {
        setStatus(refs.generateStatus, 'Loading team presenters...', false);
        return apiFetch('/api/studio/presenters')
            .then(function (res) {
                if (!res.ok) throw new Error('HTTP ' + res.status);
                return res.json();
            })
            .then(function (data) {
                state.presenters = Array.isArray(data.presenters) ? data.presenters : [];
                state.engines = data.engines || {};
                var ids = state.presenters.map(function (p) { return p.presenter_id; });
                if (ids.length > 0 && ids.indexOf(state.selectedPresenterId) === -1) {
                    state.selectedPresenterId = ids[0];
                }
                renderPresenterGallery();
                setStatus(refs.generateStatus, 'Select a team presenter and script to render 1080p video.', false);
            })
            .catch(function (err) {
                setStatus(refs.generateStatus, 'Could not load presenters: ' + err.message, true);
            });
    }

    function startCameraRecording() {
        if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
            setStatus(refs.enrollStatus, 'Camera/Mic capture unavailable in this browser; upload MP4/WebM or Portrait + Voice instead.', true);
            return;
        }
        stopCameraStream();
        state.recordedChunks = [];
        state.recordedBlob = null;
        state.recordElapsedSec = 0;
        if (refs.recordTimerReadout) {
            refs.recordTimerReadout.textContent = '00:00 / 00:15';
        }

        navigator.mediaDevices.getUserMedia({ video: { width: 1280, height: 720 }, audio: true })
            .then(function (stream) {
                state.mediaStream = stream;
                if (refs.enrollPreview) {
                    refs.enrollPreview.srcObject = stream;
                    refs.enrollPreview.muted = true;
                    refs.enrollPreview.controls = false;
                    refs.enrollPreview.play().catch(function () {});
                }
                var mimeOpts = {};
                if (typeof MediaRecorder !== 'undefined' && MediaRecorder.isTypeSupported && MediaRecorder.isTypeSupported('video/webm;codecs=vp8,opus')) {
                    mimeOpts.mimeType = 'video/webm;codecs=vp8,opus';
                }
                var rec = new MediaRecorder(stream, mimeOpts);
                state.recorder = rec;
                rec.ondataavailable = function (ev) {
                    if (ev.data && ev.data.size > 0) {
                        state.recordedChunks.push(ev.data);
                    }
                };
                rec.onstop = function () {
                    if (state.recordedChunks.length > 0) {
                        state.recordedBlob = new Blob(state.recordedChunks, { type: rec.mimeType || 'video/webm' });
                        if (refs.enrollPreview) {
                            refs.enrollPreview.srcObject = null;
                            refs.enrollPreview.src = URL.createObjectURL(state.recordedBlob);
                            refs.enrollPreview.muted = false;
                            refs.enrollPreview.controls = true;
                        }
                        setStatus(refs.enrollStatus, 'Recorded ' + state.recordElapsedSec + 's presenter sample. Confirm consent and save profile.', false);
                    }
                    stopCameraStream();
                    if (refs.startRecBtn) refs.startRecBtn.disabled = false;
                    if (refs.stopRecBtn) refs.stopRecBtn.disabled = true;
                };
                rec.start(250);
                if (refs.startRecBtn) refs.startRecBtn.disabled = true;
                if (refs.stopRecBtn) refs.stopRecBtn.disabled = false;
                setStatus(refs.enrollStatus, 'Recording live camera + microphone...', false);

                state.recordTimer = setInterval(function () {
                    state.recordElapsedSec += 1;
                    var secStr = state.recordElapsedSec < 10 ? ('0' + state.recordElapsedSec) : String(state.recordElapsedSec);
                    if (refs.recordTimerReadout) {
                        refs.recordTimerReadout.textContent = '00:' + secStr + ' / 00:15';
                    }
                    if (state.recordElapsedSec >= 15 && state.recorder && state.recorder.state === 'recording') {
                        state.recorder.stop();
                    }
                }, 1000);
            })
            .catch(function (err) {
                setStatus(refs.enrollStatus, 'Camera access denied or unavailable: ' + err.message, true);
            });
    }

    function stopCameraRecording() {
        if (state.recorder && state.recorder.state === 'recording') {
            state.recorder.stop();
        } else {
            stopCameraStream();
        }
    }

    function savePresenterProfile() {
        if (state.isSaving) return;
        var nameVal = refs.enrollName ? refs.enrollName.value.trim() : '';
        var roleVal = refs.enrollRole ? refs.enrollRole.value.trim() : 'Team Presenter';
        var consentOk = Boolean(refs.enrollConsent && refs.enrollConsent.checked);

        if (!nameVal) {
            setStatus(refs.enrollStatus, 'Enter a Presenter Name before saving.', true);
            return;
        }
        if (!consentOk) {
            setStatus(refs.enrollStatus, 'Explicit voice and likeness consent authorization is required.', true);
            return;
        }

        var mediaFile = refs.uploadMediaInput && refs.uploadMediaInput.files && refs.uploadMediaInput.files[0];
        var portraitFile = refs.uploadPortraitInput && refs.uploadPortraitInput.files && refs.uploadPortraitInput.files[0];
        var voiceFile = refs.uploadVoiceInput && refs.uploadVoiceInput.files && refs.uploadVoiceInput.files[0];

        var form = new FormData();
        form.append('name', nameVal);
        form.append('role', roleVal || 'Team Presenter');
        form.append('consent_confirmed', 'true');
        if (refs.enrollStudioBackdrop && refs.enrollStudioBackdrop.checked) {
            form.append('upgrade_studio_backdrop', 'true');
        }

        if (mediaFile) {
            form.append('media_file', mediaFile, mediaFile.name);
            form.append('source_label', 'uploaded_video');
        } else if (state.recordedBlob) {
            form.append('media_file', state.recordedBlob, 'webcam_sample.webm');
            form.append('source_label', 'webcam_recording');
        } else if (portraitFile && voiceFile) {
            form.append('portrait_file', portraitFile, portraitFile.name);
            form.append('voice_file', voiceFile, voiceFile.name);
            form.append('source_label', 'portrait_plus_voice');
        } else {
            setStatus(refs.enrollStatus, 'Record a 15s camera sample, upload an MP4/WebM clip, or provide both Portrait PNG/JPG and Voice WAV/MP3.', true);
            return;
        }

        state.isSaving = true;
        if (refs.saveProfileBtn) refs.saveProfileBtn.disabled = true;
        setStatus(refs.enrollStatus, 'Normalizing 1280x720 portrait and 24kHz voice reference...', false);

        apiFetch('/api/studio/presenters/enroll', { method: 'POST', body: form })
            .then(function (res) {
                return res.json().then(function (data) {
                    if (!res.ok) throw new Error(data.detail || ('HTTP ' + res.status));
                    return data;
                });
            })
            .then(function (data) {
                var prof = data.presenter || {};
                if (prof.presenter_id) {
                    state.selectedPresenterId = prof.presenter_id;
                }
                setStatus(refs.enrollStatus, 'Saved presenter profile: ' + (prof.name || nameVal) + ' (' + (prof.voice_duration_sec || 0) + 's voice sample).', false);
                return loadPresenters().then(function () {
                    switchTab('generate');
                });
            })
            .catch(function (err) {
                setStatus(refs.enrollStatus, 'Enrollment error: ' + err.message, true);
            })
            .finally(function () {
                state.isSaving = false;
                if (refs.saveProfileBtn) refs.saveProfileBtn.disabled = false;
            });
    }

    function syncCommercialPackVisibility() {
        if (!refs.commercialPack || !refs.layoutSelect) return;
        var isCommercial = refs.layoutSelect.value === 'marketing_commercial';
        refs.commercialPack.classList.toggle('ps-hidden', !isCommercial);
    }

    function useActiveCampaignScript() {
        var found = '';
        var foundHeadline = '';
        var foundOffer = '';
        var foundCta = '';
        if (typeof window.getAmsCanvasState === 'function') {
            try {
                var snap = window.getAmsCanvasState();
                var nodes = (snap && Array.isArray(snap.canvas_nodes))
                    ? snap.canvas_nodes
                    : ((snap && Array.isArray(snap.nodes)) ? snap.nodes : []);
                nodes.forEach(function (n) {
                    if (n && n.data) {
                        if (!found) {
                            var cand = n.data.hook_text || n.data.script || n.data.narrative || n.data.vo_script || n.data.hook || '';
                            if (typeof cand === 'string' && cand.trim().length >= 16) {
                                found = cand.trim();
                            }
                        }
                        if (!foundHeadline) {
                            var hlCand = n.data.headline || n.data.title || n.data.campaign_name || '';
                            if (typeof hlCand === 'string' && hlCand.trim().length >= 4) {
                                foundHeadline = hlCand.trim();
                            }
                        }
                        if (!foundOffer) {
                            var ofCand = n.data.offer_badge || n.data.offer || n.data.badge || '';
                            if (typeof ofCand === 'string' && ofCand.trim().length >= 3) {
                                foundOffer = ofCand.trim();
                            }
                        }
                        if (!foundCta) {
                            var ctaCand = n.data.cta_text || n.data.cta || n.data.call_to_action || '';
                            if (typeof ctaCand === 'string' && ctaCand.trim().length >= 3) {
                                foundCta = ctaCand.trim();
                            }
                        }
                    }
                });
            } catch (e) {}
        }
        if (!found) {
            var tas = document.querySelectorAll('.canvas-node textarea');
            for (var i = 0; i < tas.length; i += 1) {
                var v = (tas[i].value || '').trim();
                if (v.length >= 16) {
                    found = v;
                    break;
                }
            }
        }
        if (!found) {
            found = 'Our managed WordPress platform runs on Google Cloud C4D compute, delivering blazing speed, enterprise security, and twenty-four-seven expert care.';
        }
        if (refs.scriptInput) {
            refs.scriptInput.value = found;
        }
        if (refs.headlineInput && foundHeadline) {
            refs.headlineInput.value = foundHeadline;
        }
        if (refs.offerInput && foundOffer) {
            refs.offerInput.value = foundOffer;
        }
        if (refs.ctaInput && foundCta) {
            refs.ctaInput.value = foundCta;
        }
        setStatus(refs.generateStatus, 'Loaded active campaign script & creative pack.', false);
    }

    function mapEngineSelection(modeVal) {
        if (modeVal === 'vertex') {
            return { voice_engine: 'vertex_replicated', video_engine: 'omni_12_flash' };
        }
        if (modeVal === 'rpc_lipsync') {
            return { voice_engine: 'rpc_replicated', video_engine: 'omni_12_lipsync' };
        }
        if (modeVal === 'deterministic') {
            return { voice_engine: 'deterministic', video_engine: 'deterministic' };
        }
        return { voice_engine: 'auto', video_engine: 'auto' };
    }

    function renderGeneratedResult(data) {
        state.lastGeneratedResult = data;
        if (refs.outputVideo) {
            refs.outputVideo.src = data.video_url;
            refs.outputVideo.classList.remove('ps-hidden');
            refs.outputVideo.load();
        }
        if (refs.outputMetaRow) {
            clearChildren(refs.outputMetaRow);
            refs.outputMetaRow.appendChild(el('span', 'ps-meta-tag', 'Voice: ' + (data.voice_engine_used || 'auto')));
            refs.outputMetaRow.appendChild(el('span', 'ps-meta-tag', 'Video: ' + (data.video_engine_used || 'auto')));
            refs.outputMetaRow.appendChild(el('span', 'ps-meta-tag', (data.duration_sec || 0) + 's · ' + (data.width || 1920) + 'x' + (data.height || 1080)));
            refs.outputMetaRow.appendChild(el('span', 'ps-meta-tag', (data.audio_lufs !== undefined ? data.audio_lufs.toFixed(1) : '-16.0') + ' LUFS'));
            if (data.music_bed_used && data.music_bed_used !== 'none') {
                refs.outputMetaRow.appendChild(el('span', 'ps-meta-tag', 'Music: ' + data.music_bed_used));
            }
            if (data.commercial_scenes && data.commercial_scenes > 1) {
                refs.outputMetaRow.appendChild(el('span', 'ps-meta-tag', data.commercial_scenes + '-Scene Ad'));
            }
            if (data.nb3_visual_pack === 'nb3_enhanced') {
                refs.outputMetaRow.appendChild(el('span', 'ps-meta-tag', 'NB3 Enhanced'));
            }
            if (data.locale) {
                refs.outputMetaRow.appendChild(el('span', 'ps-meta-tag', 'Market: ' + String(data.locale).toUpperCase()));
            }
            if (data.studio_backdrop_upgraded) {
                refs.outputMetaRow.appendChild(el('span', 'ps-meta-tag', 'NB3 Studio Lock'));
            }
        }
        if (refs.addToCanvasBtn) {
            refs.addToCanvasBtn.disabled = false;
        }
    }

    function generateTalkingVideo() {
        if (state.isGenerating) return;
        var scriptVal = refs.scriptInput ? refs.scriptInput.value.trim() : '';
        var consentOk = Boolean(refs.generateConsent && refs.generateConsent.checked);

        if (!scriptVal) {
            setStatus(refs.generateStatus, 'Enter a spoken presenter script.', true);
            return;
        }
        if (!consentOk) {
            setStatus(refs.generateStatus, 'Confirm voice and likeness authorization before generating.', true);
            return;
        }

        var enginePair = mapEngineSelection(refs.engineSelect ? refs.engineSelect.value : 'auto');
        var rawPillsText = refs.pillsInput ? refs.pillsInput.value.trim() : '';
        var featurePills = rawPillsText
            ? rawPillsText.split(/[\n,]+/).map(function (s) { return s.trim(); }).filter(Boolean).slice(0, 3)
            : [];
        var payload = {
            presenter_id: state.selectedPresenterId || 'brand_source_presenter',
            script: scriptVal,
            layout: refs.layoutSelect ? refs.layoutSelect.value : 'marketing_commercial',
            aspect_ratio: refs.aspectSelect ? refs.aspectSelect.value : '16:9',
            voice_engine: enginePair.voice_engine,
            video_engine: enginePair.video_engine,
            headline: refs.headlineInput ? refs.headlineInput.value.trim() : '',
            offer_badge: refs.offerInput ? refs.offerInput.value.trim() : '',
            cta_text: refs.ctaInput ? refs.ctaInput.value.trim() : '',
            music_bed: refs.musicSelect ? refs.musicSelect.value : 'auto',
            nb3_visual_pack: refs.nb3PackSelect ? refs.nb3PackSelect.value : 'nb3_enhanced',
            locale: refs.localeSelect ? refs.localeSelect.value : 'en',
            use_studio_backdrop: Boolean(refs.studioBackdropToggle && refs.studioBackdropToggle.checked),
            feature_pills: featurePills,
            consent_confirmed: true
        };

        state.isGenerating = true;
        if (refs.generateBtn) refs.generateBtn.disabled = true;
        if (refs.addToCanvasBtn) refs.addToCanvasBtn.disabled = true;
        setStatus(refs.generateStatus, 'Cloning voice, mastering -16 LUFS audio, and rendering lip-synced 1080p presenter video...', false);
        if (typeof window.amsTelemetryStart === 'function') {
            window.amsTelemetryStart('presenter_studio', 'Rendering Team Presenter video...', null, refs.generateStatus);
        }

        apiFetch('/api/studio/presenters/generate', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
        })
            .then(function (res) {
                return res.json().then(function (data) {
                    if (!res.ok) throw new Error(data.detail || ('HTTP ' + res.status));
                    return data;
                });
            })
            .then(function (data) {
                renderGeneratedResult(data);
                var doneMsg = 'Rendered ' + (data.video_filename || 'presenter video') + ' (' + data.voice_engine_used + ' + ' + data.video_engine_used + ').';
                setStatus(refs.generateStatus, doneMsg, false);
                if (typeof window.amsTelemetryDone === 'function') {
                    window.amsTelemetryDone('presenter_studio', null, refs.generateStatus, doneMsg);
                }
            })
            .catch(function (err) {
                setStatus(refs.generateStatus, 'Generation failed: ' + err.message, true);
            })
            .finally(function () {
                state.isGenerating = false;
                if (refs.generateBtn) refs.generateBtn.disabled = false;
            });
    }

    function addOutputToStage3Canvas() {
        var data = state.lastGeneratedResult;
        if (!data || !data.video_url) return;
        if (typeof window.spawnAssetOnWorkbench === 'function') {
            window.spawnAssetOnWorkbench(
                'presenter_' + Date.now(),
                'video',
                data.video_url,
                (data.presenter_name || 'Team Presenter') + ' (' + (data.layout || 'split_screen_meet') + ')',
                String(data.duration_sec || 6) + 's',
                data.portrait_url || ''
            );
            closeModal();
        } else {
            setStatus(refs.generateStatus, 'Canvas workbench launcher not available on this page.', true);
        }
    }

    function buildModalDom() {
        if (document.getElementById('presenter-studio-modal')) return;

        var modal = el('div');
        modal.id = 'presenter-studio-modal';
        modal.setAttribute('role', 'dialog');
        modal.setAttribute('aria-modal', 'true');
        modal.setAttribute('aria-label', 'Team Presenter Studio');
        refs.modal = modal;

        var card = el('div', 'ps-modal-card');

        // Header
        var hdr = el('div', 'ps-header');
        var titleWrap = el('div', 'ps-header-title-wrap');
        titleWrap.appendChild(el('h2', 'ps-header-title', 'AI Marketing Team Presenter Studio'));
        titleWrap.appendChild(el('p', 'ps-header-sub', 'Real-voice cloning, lip-synced 1080p commercials, and Nano Banana 3 visual packs'));
        hdr.appendChild(titleWrap);

        var closeBtn = el('button', 'ps-btn-secondary btn-sm', 'Close');
        closeBtn.type = 'button';
        closeBtn.id = 'ps-modal-close-btn';
        closeBtn.addEventListener('click', closeModal);
        hdr.appendChild(closeBtn);
        card.appendChild(hdr);

        // Tabs
        var tabBar = el('div', 'ps-tab-bar');
        var tabEnrollBtn = el('button', 'ps-tab-btn', '1. Record / Enroll Team Member');
        tabEnrollBtn.type = 'button';
        tabEnrollBtn.id = 'ps-tab-enroll-btn';
        tabEnrollBtn.addEventListener('click', function () { switchTab('enroll'); });
        refs.tabEnrollBtn = tabEnrollBtn;
        tabBar.appendChild(tabEnrollBtn);

        var tabGenerateBtn = el('button', 'ps-tab-btn is-active', '2. Generate Talking Presenter Video');
        tabGenerateBtn.type = 'button';
        tabGenerateBtn.id = 'ps-tab-generate-btn';
        tabGenerateBtn.addEventListener('click', function () { switchTab('generate'); });
        refs.tabGenerateBtn = tabGenerateBtn;
        tabBar.appendChild(tabGenerateBtn);
        card.appendChild(tabBar);

        // Tab 1: Record / Enroll Team Member
        var panelEnroll = el('div', 'ps-panel');
        panelEnroll.id = 'ps-panel-enroll';
        refs.panelEnroll = panelEnroll;

        var enrollGrid = el('div', 'ps-grid-2');

        // Left: Camera Capture + Upload Fallback
        var enrollLeft = el('div', 'ps-card-box');
        enrollLeft.appendChild(el('h3', 'ps-section-heading', 'Live Camera + Mic Sample or Media Upload'));
        var previewVid = el('video', 'ps-video-stage');
        previewVid.id = 'ps-enroll-preview';
        previewVid.muted = true;
        previewVid.setAttribute('playsinline', '');
        refs.enrollPreview = previewVid;
        enrollLeft.appendChild(previewVid);

        var recRow = el('div', 'ps-controls-row');
        var startRecBtn = el('button', 'ps-btn-secondary btn-sm', 'Start 15s Recording');
        startRecBtn.type = 'button';
        startRecBtn.id = 'ps-start-record-btn';
        startRecBtn.addEventListener('click', startCameraRecording);
        refs.startRecBtn = startRecBtn;
        recRow.appendChild(startRecBtn);

        var stopRecBtn = el('button', 'ps-btn-secondary btn-sm', 'Stop Recording');
        stopRecBtn.type = 'button';
        stopRecBtn.id = 'ps-stop-record-btn';
        stopRecBtn.disabled = true;
        stopRecBtn.addEventListener('click', stopCameraRecording);
        refs.stopRecBtn = stopRecBtn;
        recRow.appendChild(stopRecBtn);

        var timerSpan = el('span', 'ps-meta-tag', '00:00 / 00:15');
        timerSpan.id = 'ps-record-timer';
        refs.recordTimerReadout = timerSpan;
        recRow.appendChild(timerSpan);
        enrollLeft.appendChild(recRow);

        var mediaField = el('div', 'ps-field');
        mediaField.appendChild(el('label', 'ps-field-label', 'Or Upload Video (MP4 / WebM)'));
        var upMedia = el('input', 'ps-file-input');
        upMedia.type = 'file';
        upMedia.id = 'ps-upload-media';
        upMedia.accept = 'video/mp4,video/webm,video/quicktime';
        refs.uploadMediaInput = upMedia;
        mediaField.appendChild(upMedia);
        enrollLeft.appendChild(mediaField);

        var pairRow = el('div', 'ps-grid-2');
        var portField = el('div', 'ps-field');
        portField.appendChild(el('label', 'ps-field-label', 'Portrait Image (PNG / JPG)'));
        var upPort = el('input', 'ps-file-input');
        upPort.type = 'file';
        upPort.id = 'ps-upload-portrait';
        upPort.accept = 'image/png,image/jpeg,image/webp';
        refs.uploadPortraitInput = upPort;
        portField.appendChild(upPort);
        pairRow.appendChild(portField);

        var voiceField = el('div', 'ps-field');
        voiceField.appendChild(el('label', 'ps-field-label', 'Voice Sample (WAV / MP3)'));
        var upVoice = el('input', 'ps-file-input');
        upVoice.type = 'file';
        upVoice.id = 'ps-upload-voice';
        upVoice.accept = 'audio/wav,audio/mpeg,audio/mp4,audio/webm';
        refs.uploadVoiceInput = upVoice;
        voiceField.appendChild(upVoice);
        pairRow.appendChild(voiceField);
        enrollLeft.appendChild(pairRow);

        enrollGrid.appendChild(enrollLeft);

        // Right: Profile Details & Consent
        var enrollRight = el('div', 'ps-card-box');
        enrollRight.appendChild(el('h3', 'ps-section-heading', 'Presenter Identity & Consent'));

        var nameField = el('div', 'ps-field');
        nameField.appendChild(el('label', 'ps-field-label', 'Presenter Name'));
        var nameInp = el('input', 'ps-input');
        nameInp.type = 'text';
        nameInp.id = 'ps-enroll-name';
        nameInp.placeholder = 'e.g., Brand Lead Georgieva';
        refs.enrollName = nameInp;
        nameField.appendChild(nameInp);
        enrollRight.appendChild(nameField);

        var roleField = el('div', 'ps-field');
        roleField.appendChild(el('label', 'ps-field-label', 'Role / Title'));
        var roleInp = el('input', 'ps-input');
        roleInp.type = 'text';
        roleInp.id = 'ps-enroll-role';
        roleInp.placeholder = 'e.g., Product Marketing Lead';
        refs.enrollRole = roleInp;
        roleField.appendChild(roleInp);
        enrollRight.appendChild(roleField);

        var consentLabel = el('label', 'ps-consent-row');
        var consentCb = el('input');
        consentCb.type = 'checkbox';
        consentCb.id = 'ps-enroll-consent';
        refs.enrollConsent = consentCb;
        consentLabel.appendChild(consentCb);
        consentLabel.appendChild(el('span', null, 'I confirm this team member authorizes AI voice & talking-presenter synthesis'));
        enrollRight.appendChild(consentLabel);

        var enrollStudioLbl = el('label', 'ps-consent-row');
        var enrollStudioCb = el('input');
        enrollStudioCb.type = 'checkbox';
        enrollStudioCb.id = 'ps-enroll-studio-backdrop';
        refs.enrollStudioBackdrop = enrollStudioCb;
        enrollStudioLbl.appendChild(enrollStudioCb);
        enrollStudioLbl.appendChild(el('span', null, 'Upgrade backdrop to dark-emerald Broadcast Studio (Nano Banana 3 Binary Mask)'));
        enrollRight.appendChild(enrollStudioLbl);

        var saveBtn = el('button', 'ps-btn-primary btn-primary', 'Save Presenter Profile');
        saveBtn.type = 'button';
        saveBtn.id = 'ps-save-profile-btn';
        saveBtn.addEventListener('click', savePresenterProfile);
        refs.saveProfileBtn = saveBtn;
        enrollRight.appendChild(saveBtn);

        var enrollStatus = el('div', 'ps-status-text', 'Ready to enroll a team presenter.');
        enrollStatus.id = 'ps-enroll-status';
        refs.enrollStatus = enrollStatus;
        enrollRight.appendChild(enrollStatus);

        enrollGrid.appendChild(enrollRight);
        panelEnroll.appendChild(enrollGrid);
        card.appendChild(panelEnroll);

        // Tab 2: Generate Talking Presenter Video
        var panelGen = el('div', 'ps-panel is-active');
        panelGen.id = 'ps-panel-generate';
        refs.panelGenerate = panelGen;

        var genGrid = el('div', 'ps-grid-2');

        // Left: Gallery + Script + Options
        var genLeft = el('div', 'ps-card-box');
        genLeft.appendChild(el('h3', 'ps-section-heading', '1. Choose Team Presenter'));
        var gallery = el('div', 'ps-gallery-grid');
        gallery.id = 'ps-presenter-gallery';
        refs.presenterGallery = gallery;
        genLeft.appendChild(gallery);

        var scriptHdr = el('div', 'ps-controls-row');
        scriptHdr.appendChild(el('label', 'ps-field-label', '2. Spoken Script'));
        var useScriptBtn = el('button', 'ps-btn-secondary btn-sm', 'Use Active Campaign Script');
        useScriptBtn.type = 'button';
        useScriptBtn.id = 'ps-use-active-script-btn';
        useScriptBtn.addEventListener('click', useActiveCampaignScript);
        scriptHdr.appendChild(useScriptBtn);
        genLeft.appendChild(scriptHdr);

        var scriptTa = el('textarea', 'ps-textarea');
        scriptTa.id = 'ps-script-input';
        scriptTa.value = 'Our managed WordPress platform runs on Google Cloud C4D compute, delivering blazing speed, enterprise security, and twenty-four-seven expert care.';
        refs.scriptInput = scriptTa;
        genLeft.appendChild(scriptTa);

        var optsRow = el('div', 'ps-grid-2');
        var layoutField = el('div', 'ps-field');
        layoutField.appendChild(el('label', 'ps-field-label', 'Broadcast Layout'));
        var layoutSel = el('select', 'ps-select');
        layoutSel.id = 'ps-layout-select';
        [
            ['marketing_commercial', 'Marketing Commercial (4-Scene Ad)'],
            ['split_screen_meet', 'Split-Screen Slide + Presenter'],
            ['fullscreen', 'Fullscreen Spokesperson'],
            ['pip_overlay', 'PiP Over Campaign Clip']
        ].forEach(function (pair) {
            var opt = el('option', null, pair[1]);
            opt.value = pair[0];
            layoutSel.appendChild(opt);
        });
        layoutSel.value = 'marketing_commercial';
        layoutSel.addEventListener('change', syncCommercialPackVisibility);
        refs.layoutSelect = layoutSel;
        layoutField.appendChild(layoutSel);
        optsRow.appendChild(layoutField);

        var arField = el('div', 'ps-field');
        arField.appendChild(el('label', 'ps-field-label', 'Aspect Ratio'));
        var arSel = el('select', 'ps-select');
        arSel.id = 'ps-aspect-select';
        [
            ['16:9', '16:9 Landscape (1080p)'],
            ['9:16', '9:16 Vertical Short']
        ].forEach(function (pair) {
            var opt = el('option', null, pair[1]);
            opt.value = pair[0];
            arSel.appendChild(opt);
        });
        refs.aspectSelect = arSel;
        arField.appendChild(arSel);
        optsRow.appendChild(arField);
        genLeft.appendChild(optsRow);

        var creativePack = el('div', 'ps-creative-pack');
        creativePack.id = 'ps-commercial-pack';
        creativePack.appendChild(el('div', 'ps-creative-header', 'Commercial Creative Pack'));
        refs.commercialPack = creativePack;

        var cpRow1 = el('div', 'ps-grid-2');
        var hlField = el('div', 'ps-field');
        hlField.appendChild(el('label', 'ps-field-label', 'Ad Headline'));
        var hlInp = el('input', 'ps-input');
        hlInp.type = 'text';
        hlInp.id = 'ps-headline-input';
        hlInp.value = 'CloudHost on Google Cloud';
        hlInp.placeholder = 'CloudHost on Google Cloud';
        refs.headlineInput = hlInp;
        hlField.appendChild(hlInp);
        cpRow1.appendChild(hlField);

        var offField = el('div', 'ps-field');
        offField.appendChild(el('label', 'ps-field-label', 'Offer / Proof Badge'));
        var offInp = el('input', 'ps-input');
        offInp.type = 'text';
        offInp.id = 'ps-offer-input';
        offInp.value = 'NEW · GOOGLE CLOUD C4D';
        offInp.placeholder = 'NEW · GOOGLE CLOUD C4D';
        refs.offerInput = offInp;
        offField.appendChild(offInp);
        cpRow1.appendChild(offField);
        creativePack.appendChild(cpRow1);

        var cpRow2 = el('div', 'ps-grid-2');
        var ctaField = el('div', 'ps-field');
        ctaField.appendChild(el('label', 'ps-field-label', 'CTA Button'));
        var ctaInp = el('input', 'ps-input');
        ctaInp.type = 'text';
        ctaInp.id = 'ps-cta-input';
        ctaInp.value = 'Start Free Migration';
        ctaInp.placeholder = 'Start Free Migration';
        refs.ctaInput = ctaInp;
        ctaField.appendChild(ctaInp);
        cpRow2.appendChild(ctaField);

        var musField = el('div', 'ps-field');
        musField.appendChild(el('label', 'ps-field-label', 'Music Bed'));
        var musSel = el('select', 'ps-select');
        musSel.id = 'ps-music-select';
        [
            ['auto', 'Auto (Lyria 3 Upbeat)'],
            ['lyria_upbeat', 'Lyria 3 Upbeat Tech'],
            ['none', 'Voice Only (Room Tone)']
        ].forEach(function (pair) {
            var opt = el('option', null, pair[1]);
            opt.value = pair[0];
            musSel.appendChild(opt);
        });
        musSel.value = 'auto';
        refs.musicSelect = musSel;
        musField.appendChild(musSel);
        cpRow2.appendChild(musField);
        creativePack.appendChild(cpRow2);

        var pillsField = el('div', 'ps-field');
        pillsField.appendChild(el('label', 'ps-field-label', 'Scene 2 Feature Pills (comma-separated, max 3)'));
        var pillsInp = el('input', 'ps-input');
        pillsInp.type = 'text';
        pillsInp.id = 'ps-pills-input';
        pillsInp.value = '40% Faster TTFB, AI Anti-Bot & Backups, 24/7 WP Cloud Experts';
        pillsInp.placeholder = '40% Faster TTFB, AI Anti-Bot & Backups, 24/7 WP Cloud Experts';
        refs.pillsInput = pillsInp;
        pillsField.appendChild(pillsInp);
        creativePack.appendChild(pillsField);

        var cpRow3 = el('div', 'ps-grid-2');
        var nb3PackField = el('div', 'ps-field');
        nb3PackField.appendChild(el('label', 'ps-field-label', 'Nano Banana 3 Visual Pack'));
        var nb3PackSel = el('select', 'ps-select');
        nb3PackSel.id = 'ps-nb3-pack-select';
        [
            ['nb3_enhanced', 'NB3 Enhanced (RGBA Parallax + Omni + SVG)'],
            ['standard', 'Standard 4-Scene Commercial']
        ].forEach(function (pair) {
            var opt = el('option', null, pair[1]);
            opt.value = pair[0];
            nb3PackSel.appendChild(opt);
        });
        nb3PackSel.value = 'nb3_enhanced';
        refs.nb3PackSelect = nb3PackSel;
        nb3PackField.appendChild(nb3PackSel);
        cpRow3.appendChild(nb3PackField);

        var locField = el('div', 'ps-field');
        locField.appendChild(el('label', 'ps-field-label', 'End-Card Market (NB3 SVG)'));
        var locSel = el('select', 'ps-select');
        locSel.id = 'ps-locale-select';
        [
            ['en', 'EN · English (Global)'],
            ['de', 'DE · Deutsch (DACH)'],
            ['es', 'ES · Español (LATAM / ES)'],
            ['fr', 'FR · Français (FR / EMEA)']
        ].forEach(function (pair) {
            var opt = el('option', null, pair[1]);
            opt.value = pair[0];
            locSel.appendChild(opt);
        });
        locSel.value = 'en';
        refs.localeSelect = locSel;
        locField.appendChild(locSel);
        cpRow3.appendChild(locField);
        creativePack.appendChild(cpRow3);

        var studioBackdropLbl = el('label', 'ps-consent-row');
        var studioBackdropCb = el('input');
        studioBackdropCb.type = 'checkbox';
        studioBackdropCb.id = 'ps-studio-backdrop-toggle';
        refs.studioBackdropToggle = studioBackdropCb;
        studioBackdropLbl.appendChild(studioBackdropCb);
        studioBackdropLbl.appendChild(el('span', null, 'Apply NB3 Binary-Mask Broadcast Studio Backdrop to Presenter'));
        creativePack.appendChild(studioBackdropLbl);

        genLeft.appendChild(creativePack);
        syncCommercialPackVisibility();

        var engField = el('div', 'ps-field');
        engField.appendChild(el('label', 'ps-field-label', 'Voice & Lip-Sync Engine'));
        var engSel = el('select', 'ps-select');
        engSel.id = 'ps-engine-select';
        [
            ['auto', 'Auto (Real Voice + Lip-Sync)'],
            ['vertex', 'Vertex Native (Omni 1.2 + 3.8 TTS)'],
            ['rpc_lipsync', 'Studio Lip-Sync (Omni 1.2 + Voice Clone)'],
            ['deterministic', 'Fast Offline Preview']
        ].forEach(function (pair) {
            var opt = el('option', null, pair[1]);
            opt.value = pair[0];
            engSel.appendChild(opt);
        });
        refs.engineSelect = engSel;
        engField.appendChild(engSel);
        genLeft.appendChild(engField);

        var genConsentLbl = el('label', 'ps-consent-row');
        var genConsentCb = el('input');
        genConsentCb.type = 'checkbox';
        genConsentCb.id = 'ps-generate-consent';
        genConsentCb.checked = true;
        refs.generateConsent = genConsentCb;
        genConsentLbl.appendChild(genConsentCb);
        genConsentLbl.appendChild(el('span', null, 'Authorized presenter voice & likeness synthesis'));
        genLeft.appendChild(genConsentLbl);

        var genBtn = el('button', 'ps-btn-primary btn-primary', 'Generate Talking Video');
        genBtn.type = 'button';
        genBtn.id = 'ps-generate-video-btn';
        genBtn.addEventListener('click', generateTalkingVideo);
        refs.generateBtn = genBtn;
        genLeft.appendChild(genBtn);

        genGrid.appendChild(genLeft);

        // Right: Video Output & Stage 3 Canvas Export
        var genRight = el('div', 'ps-card-box');
        genRight.appendChild(el('h3', 'ps-section-heading', '3. Broadcast Preview & Canvas Delivery'));

        var outVid = el('video', 'ps-video-stage ps-hidden');
        outVid.id = 'ps-output-video';
        outVid.controls = true;
        outVid.setAttribute('playsinline', '');
        refs.outputVideo = outVid;
        genRight.appendChild(outVid);

        var metaRow = el('div', 'ps-meta-badges');
        metaRow.id = 'ps-output-meta';
        refs.outputMetaRow = metaRow;
        genRight.appendChild(metaRow);

        var genStatus = el('div', 'ps-status-text', 'Select a presenter and click Generate Talking Video.');
        genStatus.id = 'ps-generate-status';
        refs.generateStatus = genStatus;
        genRight.appendChild(genStatus);

        var addCanvasBtn = el('button', 'ps-btn-secondary', 'Add to Stage 3 Canvas');
        addCanvasBtn.type = 'button';
        addCanvasBtn.id = 'ps-add-to-canvas-btn';
        addCanvasBtn.disabled = true;
        addCanvasBtn.addEventListener('click', addOutputToStage3Canvas);
        refs.addToCanvasBtn = addCanvasBtn;
        genRight.appendChild(addCanvasBtn);

        genGrid.appendChild(genRight);
        panelGen.appendChild(genGrid);
        card.appendChild(panelGen);

        modal.appendChild(card);
        modal.addEventListener('click', function (ev) {
            if (ev.target === modal) {
                closeModal();
            }
        });
        document.body.appendChild(modal);
    }

    function openModal(defaultTab) {
        buildModalDom();
        if (refs.modal) {
            refs.modal.classList.add('is-open');
        }
        if (defaultTab) {
            switchTab(defaultTab);
        }
        loadPresenters();
    }

    function closeModal() {
        stopCameraStream();
        if (refs.modal) {
            refs.modal.classList.remove('is-open');
        }
    }

    if (typeof window !== 'undefined') {
        window.openPresenterStudioModal = openModal;
        window.closePresenterStudioModal = closeModal;
    }

    function boot() {
        buildModalDom();
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', boot);
    } else {
        boot();
    }
})();
