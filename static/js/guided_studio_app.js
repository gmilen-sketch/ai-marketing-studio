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
 * Guided Studio ("App Mode") Controller & Shared Bidirectional DAG State Bridge.
 *
 * Implements ComfyUI's App Mode / Linear Mode cleanly over the All-Google 4-Model
 * Benchmark Video DAG and shares live state with Pro Graph (pro_graph_dag.js):
 *   Gemini 4 (Director & Repair) -> Nano Banana 3 (Locked Keyframes)
 *   -> Gemini Omni 1.2 (Chained Video Beats) -> Decision 1 (8-Benchmark Gate)
 *
 * Strict DOM hygiene: uses createElement/textContent exclusively (0 innerHTML).
 */
(function () {
    'use strict';

    const STORAGE_KEY = 'ams_studio_view_mode';
    const SUBMODE_KEY = 'ams_pro_graph_submode';
    let currentMode = 'guided';
    let currentProSubmode = 'dag';
    let currentStep = 1;
    let lastPipelineResult = null;
    let isRunningPipeline = false;
    let enrolledPresenters = [];
    let selectedPresenterId = '';
    const stateListeners = [];

    const defaultBeats = [
        {
            title: '0-2s Pattern-Interrupt Hook',
            script: 'Rapid handheld push-in on an energetic founder reacting to an instant 3X checkout speed surge, bold editorial studio lighting with immediate frame-0 motion.',
            caption: 'Still losing shoppers to slow checkouts?',
            duration_seconds: 2,
            lipsync_mode: 'auto',
        },
        {
            title: '2-6s Product Proof & Speed Demo',
            script: 'Crisp tactile macro tracking shot over a live glass dashboard displaying instant EdgeCache acceleration and zero-latency checkout on Google Cloud.',
            caption: '3X faster loads on Google Cloud.',
            duration_seconds: 4,
            lipsync_mode: 'auto',
        },
        {
            title: '6-9s Offer & Safe-Zone CTA',
            script: 'Clean locked-off hero showcase of the sleek modern workspace with uncluttered center-lower-third room for high-contrast conversion overlay.',
            caption: 'Launch faster today. Start free.',
            duration_seconds: 3,
            lipsync_mode: 'auto',
        },
    ];

    let editableBeats = defaultBeats.map((b) => Object.assign({}, b));

    function el(tag, className, text) {
        const node = document.createElement(tag);
        if (className) node.className = className;
        if (text !== undefined && text !== null) node.textContent = String(text);
        return node;
    }

    function clearChildren(node) {
        if (!node) return;
        while (node.firstChild) node.removeChild(node.firstChild);
    }

    function notifyStateChange(reason) {
        stateListeners.forEach((fn) => {
            try {
                fn(reason || 'update');
            } catch (_) {
                // Keep listeners isolated
            }
        });
    }

    function autoFitGuidedTextarea(ta) {
        if (!ta) return;
        ta.style.height = 'auto';
        const nextH = Math.max(64, Math.min(240, ta.scrollHeight + 2));
        ta.style.height = nextH + 'px';
    }

    function autoFitAllGuidedTextareas() {
        document.querySelectorAll('#guided-studio-shell .gs-textarea').forEach((ta) => {
            autoFitGuidedTextarea(ta);
        });
    }

    function showValidationError(message) {
        const box = document.getElementById('gs-validation-error');
        if (!box) return;
        if (message) {
            box.textContent = String(message);
            box.classList.add('visible');
        } else {
            box.textContent = '';
            box.classList.remove('visible');
        }
    }

    function getPresenterNameById(pid) {
        const clean = String(pid || '').trim();
        if (!clean) return '';
        const match = enrolledPresenters.find((p) => String(p.presenter_id || '') === clean);
        return match ? String(match.display_name || match.name || clean) : clean;
    }

    function populateGuidedPresenterSelect(list) {
        const sel = document.getElementById('gs-input-presenter');
        if (!sel) return;
        const wanted = selectedPresenterId || sel.value || '';
        clearChildren(sel);

        const defaultOpt = document.createElement('option');
        defaultOpt.value = '';
        defaultOpt.textContent = 'AI Presenter (Auto)';
        sel.appendChild(defaultOpt);

        (Array.isArray(list) ? list : []).forEach((p) => {
            const pid = String(p.presenter_id || '').trim();
            if (!pid) return;
            const opt = document.createElement('option');
            opt.value = pid;
            const name = String(p.display_name || p.name || pid);
            const role = String(p.role || '').trim();
            opt.textContent = role ? (name + ' — ' + role) : name;
            sel.appendChild(opt);
        });

        const hasWanted = Array.from(sel.options).some((o) => o.value === wanted);
        sel.value = hasWanted ? wanted : '';
        selectedPresenterId = sel.value;
    }

    async function refreshPresenters(preloadedList) {
        if (Array.isArray(preloadedList)) {
            enrolledPresenters = preloadedList.slice();
            populateGuidedPresenterSelect(enrolledPresenters);
            notifyStateChange('presenters');
            return enrolledPresenters;
        }
        try {
            const resp = await fetch('/api/studio/presenters', { credentials: 'same-origin' });
            if (!resp.ok) return enrolledPresenters;
            const data = await resp.json();
            enrolledPresenters = Array.isArray(data.presenters) ? data.presenters : [];
            populateGuidedPresenterSelect(enrolledPresenters);
            notifyStateChange('presenters');
        } catch (_) {
            // Keep existing presenter list if offline
        }
        return enrolledPresenters;
    }

    function readBriefFromDom() {
        const presSel = document.getElementById('gs-input-presenter');
        const pid = presSel ? String(presSel.value || '').trim() : selectedPresenterId;
        return {
            campaign_name: String((document.getElementById('gs-input-campaign') || {}).value || '').trim(),
            audience: String((document.getElementById('gs-input-audience') || {}).value || 'Performance Marketers').trim(),
            goal: String((document.getElementById('gs-input-goal') || {}).value || 'Maximize 0-2s hook retention and conversion').trim(),
            brand_rules: String((document.getElementById('gs-input-brand') || {}).value || 'High-contrast typography, 9:16 HUD safe zones, clear CTA').trim(),
            aspect_ratio: (document.getElementById('gs-input-aspect') || {}).value || '9:16',
            pass_threshold: Number((document.getElementById('gs-input-threshold') || {}).value || 0.85),
            render_mode: (document.getElementById('gs-input-render-mode') || {}).value || 'live_google',
            postprod: (document.getElementById('gs-input-postprod') || {}).value || 'full_2026',
            presenter_id: pid,
            max_repair_rounds: Number((document.getElementById('gs-input-repairs') || {}).value || 2),
        };
    }

    function applyBriefToDom(patch) {
        if (!patch || typeof patch !== 'object') return;
        const map = {
            campaign_name: 'gs-input-campaign',
            audience: 'gs-input-audience',
            goal: 'gs-input-goal',
            brand_rules: 'gs-input-brand',
            aspect_ratio: 'gs-input-aspect',
            pass_threshold: 'gs-input-threshold',
            render_mode: 'gs-input-render-mode',
            postprod: 'gs-input-postprod',
        };
        Object.keys(map).forEach((key) => {
            if (patch[key] === undefined) return;
            const input = document.getElementById(map[key]);
            if (input) {
                input.value = String(patch[key]);
                if (input.tagName === 'TEXTAREA') autoFitGuidedTextarea(input);
            }
        });
        if (patch.presenter_id !== undefined) {
            selectedPresenterId = String(patch.presenter_id || '').trim();
            const presSel = document.getElementById('gs-input-presenter');
            if (presSel) {
                const exists = Array.from(presSel.options).some((o) => o.value === selectedPresenterId);
                if (selectedPresenterId && !exists) {
                    const tmpOpt = document.createElement('option');
                    tmpOpt.value = selectedPresenterId;
                    tmpOpt.textContent = getPresenterNameById(selectedPresenterId);
                    presSel.appendChild(tmpOpt);
                }
                presSel.value = selectedPresenterId;
            }
        }
        notifyStateChange('brief');
    }

    function setProGraphSubmode(submode, opts) {
        const next = submode === 'funnel' ? 'funnel' : 'dag';
        currentProSubmode = next;
        document.body.classList.remove('pro-submode-dag', 'pro-submode-funnel');
        document.body.classList.add(next === 'funnel' ? 'pro-submode-funnel' : 'pro-submode-dag');

        const btnDag = document.getElementById('btn-pro-submode-dag');
        const btnFunnel = document.getElementById('btn-pro-submode-funnel');
        if (btnDag) btnDag.classList.toggle('active', next === 'dag');
        if (btnFunnel) btnFunnel.classList.toggle('active', next === 'funnel');

        if (!opts || opts.persist !== false) {
            try {
                window.localStorage.setItem(SUBMODE_KEY, next);
            } catch (_) {
                // Ignore private storage errors
            }
        }

        if (currentMode === 'graph') {
            if (next === 'dag') {
                if (window.ProGraphDag && typeof window.ProGraphDag.onActivate === 'function') {
                    window.ProGraphDag.onActivate();
                }
            } else {
                window.requestAnimationFrame(() => {
                    if (typeof window.refreshCachedCanvasViewportSize === 'function') {
                        window.refreshCachedCanvasViewportSize();
                    }
                    if (typeof window.resetCanvasView === 'function') {
                        window.resetCanvasView();
                    } else if (typeof window.updateCanvasTransform === 'function') {
                        window.updateCanvasTransform();
                    }
                    if (typeof window.drawCanvasConnectors === 'function') {
                        window.drawCanvasConnectors();
                    }
                });
            }
        }
        return next;
    }

    function setStudioViewMode(mode, opts) {
        const nextMode = mode === 'graph' ? 'graph' : (mode === 'vault' ? 'vault' : 'guided');
        currentMode = nextMode;
        document.body.classList.remove('studio-mode-guided', 'studio-mode-graph', 'studio-mode-vault');
        document.body.classList.add(
            nextMode === 'graph'
                ? 'studio-mode-graph'
                : (nextMode === 'vault' ? 'studio-mode-vault' : 'studio-mode-guided')
        );

        const btnGuided = document.getElementById('btn-mode-guided');
        const btnGraph = document.getElementById('btn-mode-graph');
        const btnVault = document.getElementById('btn-mode-vault');
        if (btnGuided) btnGuided.classList.toggle('active', nextMode === 'guided');
        if (btnGraph) btnGraph.classList.toggle('active', nextMode === 'graph');
        if (btnVault) btnVault.classList.toggle('active', nextMode === 'vault');

        if (!opts || opts.persist !== false) {
            try {
                window.localStorage.setItem(STORAGE_KEY, nextMode);
            } catch (_) {
                // Ignore storage quota errors in private contexts
            }
        }

        if (nextMode === 'graph') {
            const targetSub = (opts && opts.submode) ? opts.submode : currentProSubmode;
            setProGraphSubmode(targetSub, { persist: false });
        } else if (nextMode === 'vault') {
            if (window.VaultSpokespersonWizard && typeof window.VaultSpokespersonWizard.onActivate === 'function') {
                window.VaultSpokespersonWizard.onActivate();
            }
        } else {
            window.requestAnimationFrame(autoFitAllGuidedTextareas);
        }
        notifyStateChange('mode');
        return nextMode;
    }

    function setGuidedStep(stepNum) {
        const clamped = Math.max(1, Math.min(4, Number(stepNum) || 1));
        currentStep = clamped;
        document.querySelectorAll('.gs-step-tab').forEach((btn) => {
            const s = Number(btn.getAttribute('data-step') || '1');
            btn.classList.toggle('active', s === clamped);
            btn.setAttribute('aria-selected', s === clamped ? 'true' : 'false');
        });
        document.querySelectorAll('.gs-panel').forEach((panel) => {
            const s = Number(panel.getAttribute('data-step') || '1');
            panel.classList.toggle('active', s === clamped);
        });
        const shell = document.getElementById('guided-studio-shell');
        if (shell) shell.scrollTop = 0;
        window.requestAnimationFrame(autoFitAllGuidedTextareas);
    }

    function getBeatRoleLabel(idx, total) {
        if (idx === 0) return 'Hook';
        if (idx === total - 1 && total > 1) return 'CTA';
        return 'Proof';
    }

    function moveBeat(index, delta) {
        const target = index + delta;
        if (target < 0 || target >= editableBeats.length) return;
        const item = editableBeats.splice(index, 1)[0];
        editableBeats.splice(target, 0, item);
        renderEditableBeats();
        notifyStateChange('beats');
    }

    function removeBeat(index) {
        if (editableBeats.length <= 1) return;
        editableBeats.splice(index, 1);
        renderEditableBeats();
        notifyStateChange('beats');
    }

    function addBeat(customBeat) {
        const idx = editableBeats.length + 1;
        editableBeats.push(Object.assign({
            title: 'Beat ' + idx + ': Product Proof Scene',
            script: 'Tactile product demonstration shot with crisp natural lighting and clear lower-third safe-zone framing.',
            caption: 'Built for instant growth.',
            duration_seconds: 3,
            lipsync_mode: 'auto',
        }, customBeat || {}));
        renderEditableBeats();
        notifyStateChange('beats');
        return editableBeats.length - 1;
    }

    function syncBeatsFromBrief() {
        const brief = readBriefFromDom();
        const name = brief.campaign_name || 'Your Brand';
        const audience = brief.audience || 'modern buyers';
        editableBeats = [
            {
                title: '0-2s Pattern-Interrupt Hook',
                script: 'Rapid handheld push-in spotlighting ' + name + ' in motion for ' + audience + ', bold natural editorial lighting with immediate frame-0 energy.',
                caption: 'Meet ' + name.split(' ').slice(0, 3).join(' ') + '.',
                duration_seconds: 2,
                lipsync_mode: 'auto',
            },
            {
                title: '2-6s Product Proof & Speed Demo',
                script: 'Tactile macro tracking shot demonstrating the flagship ' + name + ' workflow solving the core pain point cleanly with zero visual clutter.',
                caption: 'Built for ' + audience.split(' ').slice(0, 3).join(' ') + '.',
                duration_seconds: 4,
                lipsync_mode: 'auto',
            },
            {
                title: '6-9s Offer & Safe-Zone CTA',
                script: 'Clean locked-off hero showcase of ' + name + ' with generous uncluttered lower-third breathing room for high-contrast conversion captions.',
                caption: 'Start faster today.',
                duration_seconds: 3,
                lipsync_mode: 'auto',
            },
        ];
        renderEditableBeats();
        notifyStateChange('beats');
    }

    function renderEditableBeats() {
        const container = document.getElementById('gs-beats-editor');
        if (!container) return;
        clearChildren(container);

        const renderedBeats = (lastPipelineResult && Array.isArray(lastPipelineResult.beats))
            ? lastPipelineResult.beats
            : [];

        editableBeats.forEach((beat, idx) => {
            const card = el('div', 'gs-beat-card');
            const head = el('div', 'gs-beat-head');

            const titleRow = el('div', 'gs-beat-title-row');
            titleRow.appendChild(el('strong', '', 'Beat ' + (idx + 1)));

            const matched = renderedBeats[idx];
            const roleLabel = getBeatRoleLabel(idx, editableBeats.length);
            if (matched && typeof matched.overall_score_pct === 'number') {
                const badgeCls = matched.cache_hit
                    ? 'gs-pill gs-pill-cached'
                    : (matched.repaired ? 'gs-pill gs-pill-repair' : 'gs-pill gs-pill-pass');
                const badgeText = matched.cache_hit
                    ? ('Cached · ' + matched.overall_score_pct + '%')
                    : ('Passed · ' + matched.overall_score_pct + '%');
                titleRow.appendChild(el('span', badgeCls, badgeText));
            } else {
                titleRow.appendChild(el('span', 'gs-pill', roleLabel + ' · ' + (beat.duration_seconds || 3) + 's'));
            }
            head.appendChild(titleRow);

            const actions = el('div', 'gs-beat-actions');
            const upBtn = el('button', 'gs-icon-btn', 'Up');
            upBtn.type = 'button';
            upBtn.disabled = idx === 0;
            upBtn.setAttribute('aria-label', 'Move Beat ' + (idx + 1) + ' Up');
            upBtn.addEventListener('click', () => moveBeat(idx, -1));
            actions.appendChild(upBtn);

            const downBtn = el('button', 'gs-icon-btn', 'Down');
            downBtn.type = 'button';
            downBtn.disabled = idx === editableBeats.length - 1;
            downBtn.setAttribute('aria-label', 'Move Beat ' + (idx + 1) + ' Down');
            downBtn.addEventListener('click', () => moveBeat(idx, 1));
            actions.appendChild(downBtn);

            const delBtn = el('button', 'gs-icon-btn', 'Remove');
            delBtn.type = 'button';
            delBtn.disabled = editableBeats.length <= 1;
            delBtn.setAttribute('aria-label', 'Remove Beat ' + (idx + 1));
            delBtn.addEventListener('click', () => removeBeat(idx));
            actions.appendChild(delBtn);

            head.appendChild(actions);
            card.appendChild(head);

            if (matched && matched.keyframe_url) {
                const thumb = document.createElement('img');
                thumb.className = 'gs-media-thumb';
                thumb.src = matched.keyframe_url;
                thumb.alt = 'Locked keyframe for Beat ' + (idx + 1);
                card.appendChild(thumb);
            }

            // Labeled Title field
            const titleField = el('div', 'gs-field');
            titleField.appendChild(el('span', 'gs-micro-label', 'Beat Title'));
            const titleInput = el('input', 'gs-input');
            titleInput.type = 'text';
            titleInput.value = beat.title || '';
            titleInput.setAttribute('aria-label', 'Beat ' + (idx + 1) + ' Title');
            titleInput.addEventListener('input', (e) => {
                editableBeats[idx].title = e.target.value;
                notifyStateChange('beats');
            });
            titleField.appendChild(titleInput);
            card.appendChild(titleField);

            // Labeled Visual Direction field
            const scriptField = el('div', 'gs-field');
            scriptField.appendChild(el('span', 'gs-micro-label', 'Visual Direction (NB3 + Omni 1.2)'));
            const scriptArea = el('textarea', 'gs-textarea');
            scriptArea.value = beat.script || '';
            scriptArea.setAttribute('aria-label', 'Beat ' + (idx + 1) + ' Script');
            scriptArea.addEventListener('input', (e) => {
                editableBeats[idx].script = e.target.value;
                autoFitGuidedTextarea(scriptArea);
                notifyStateChange('beats');
            });
            scriptField.appendChild(scriptArea);
            card.appendChild(scriptField);

            // Labeled Caption / VO field
            const capField = el('div', 'gs-field');
            capField.appendChild(el('span', 'gs-micro-label', 'On-Screen Caption & Voiceover'));
            const captionInput = el('input', 'gs-input');
            captionInput.type = 'text';
            captionInput.value = beat.caption || '';
            captionInput.placeholder = '4-8 crisp words for captions and TTS';
            captionInput.setAttribute('aria-label', 'Beat ' + (idx + 1) + ' Caption & Voiceover');
            captionInput.addEventListener('input', (e) => {
                editableBeats[idx].caption = e.target.value;
                notifyStateChange('beats');
            });
            capField.appendChild(captionInput);
            card.appendChild(capField);

            // Labeled Cut Pacing row
            const durRow = el('div', 'gs-beat-head');
            durRow.appendChild(el('span', 'gs-micro-label', 'Cut Pacing'));
            const durSelect = el('select', 'gs-select');
            durSelect.style.width = 'auto';
            durSelect.setAttribute('aria-label', 'Beat ' + (idx + 1) + ' Duration');
            [2, 3, 4, 5, 6, 8].forEach((secs) => {
                const opt = document.createElement('option');
                opt.value = String(secs);
                opt.textContent = secs + 's cut';
                if (Number(beat.duration_seconds || 4) === secs) opt.selected = true;
                durSelect.appendChild(opt);
            });
            durSelect.addEventListener('change', (e) => {
                editableBeats[idx].duration_seconds = Number(e.target.value) || 4;
                notifyStateChange('beats');
            });
            durRow.appendChild(durSelect);
            card.appendChild(durRow);

            // Labeled Lip-Sync row (Omni 1.2 Flash default-where-required)
            const lsRow = el('div', 'gs-beat-head');
            lsRow.appendChild(el('span', 'gs-micro-label', 'Lip-Sync'));
            const lsSelect = el('select', 'gs-select');
            lsSelect.style.width = 'auto';
            lsSelect.setAttribute('aria-label', 'Beat ' + (idx + 1) + ' Lip-Sync');
            const curLsMode = beat.lipsync_mode || 'auto';
            [
                ['auto', 'Auto (Talking Shots)'],
                ['always', 'Always On (Omni 1.2 Flash)'],
                ['off', 'Off (Standard Motion)'],
            ].forEach((pair) => {
                const opt = document.createElement('option');
                opt.value = pair[0];
                opt.textContent = pair[1];
                if (curLsMode === pair[0]) opt.selected = true;
                lsSelect.appendChild(opt);
            });
            lsSelect.addEventListener('change', (e) => {
                editableBeats[idx].lipsync_mode = e.target.value || 'auto';
                notifyStateChange('beats');
            });
            lsRow.appendChild(lsSelect);
            card.appendChild(lsRow);

            container.appendChild(card);
        });

        window.requestAnimationFrame(autoFitAllGuidedTextareas);
    }

    function renderPipelineResults(result) {
        lastPipelineResult = result;
        window.lastGuidedPipelineResult = result;
        renderEditableBeats();

        // Step 3: Fluid Motion Video Cards & Dynamic Subgraph Expansion Log
        const motionGrid = document.getElementById('gs-motion-beats');
        const expansionLog = document.getElementById('gs-expansion-log');
        if (motionGrid) {
            clearChildren(motionGrid);
            (result.beats || []).forEach((b) => {
                const card = el('div', 'gs-beat-card');
                const head = el('div', 'gs-beat-head');
                head.appendChild(el('strong', '', b.title || ('Beat ' + b.beat_index)));

                const pillClass = b.cache_hit
                    ? 'gs-pill gs-pill-cached'
                    : (b.repaired ? 'gs-pill gs-pill-repair' : 'gs-pill gs-pill-pass');
                const pillLabel = b.cache_hit
                    ? 'CACHED'
                    : (b.repaired ? 'AUTO-REPAIRED (' + b.attempts + 'x)' : 'PASSED 1ST TRY');
                head.appendChild(el('span', pillClass, pillLabel));
                card.appendChild(head);

                if (b.video_url) {
                    const vid = document.createElement('video');
                    vid.className = 'gs-beat-video';
                    vid.controls = true;
                    vid.playsInline = true;
                    vid.muted = true;
                    vid.preload = 'metadata';
                    if (b.keyframe_url) vid.poster = b.keyframe_url;
                    vid.src = b.video_url;
                    card.appendChild(vid);
                } else if (b.keyframe_url) {
                    const img = document.createElement('img');
                    img.className = 'gs-media-thumb';
                    img.src = b.keyframe_url;
                    img.alt = 'Beat ' + b.beat_index + ' keyframe';
                    card.appendChild(img);
                }

                card.appendChild(el('div', 'gs-step-role', 'Engine: ' + (b.engine || 'gemini_omni_1.2')));
                const lsLabel = b.lipsync_applied
                    ? 'Lip-Sync: Omni 1.2 Flash Synced'
                    : ((b.lipsync_mode || 'auto') === 'off'
                        ? 'Lip-Sync: Off'
                        : 'Lip-Sync: Auto (B-Roll)');
                card.appendChild(el('div', 'gs-step-role', lsLabel));
                if (b.presenter_name || b.presenter_id) {
                    const spName = b.presenter_name || getPresenterNameById(b.presenter_id);
                    card.appendChild(el('div', 'gs-step-role', 'Spokesperson: ' + spName + ' (Cloned Voice + Omni 1.2 Flash)'));
                }
                const judgeTag = b.judge_mode === 'vertex_vlm_multimodal_critic'
                    ? ('Pixel Audit (' + (b.judge_model_used || 'gemini-4-neon') + ')')
                    : (b.judge_mode === 'gemini_decision_1_sdk' || b.judge_mode === 'gemini_decision_1_rest'
                        ? 'Decision 1 Live'
                        : 'Offline Probe (No Pixel Audit)');
                card.appendChild(el('div', 'gs-step-role', judgeTag + ': ' + b.overall_score_pct + '% (' + b.route_action + ')'));
                if (b.visual_critique) {
                    card.appendChild(el('div', 'gs-log-item', b.visual_critique));
                }

                if (Array.isArray(b.history) && b.history.length > 1) {
                    const trail = b.history
                        .map((h) => 'Try ' + h.attempt + ': ' + h.overall_score_pct + '% (' + h.route_action + ')')
                        .join(' -> ');
                    card.appendChild(el('div', 'gs-log-item', trail));
                }
                motionGrid.appendChild(card);
            });
        }

        if (expansionLog) {
            clearChildren(expansionLog);
            const exps = result.expansions || [];
            if (exps.length === 0) {
                expansionLog.appendChild(
                    el('div', 'gs-log-item', 'All beats passed Decision 1 benchmark thresholds on the first attempt (0 automatic repairs required).')
                );
            } else {
                exps.forEach((exp) => {
                    expansionLog.appendChild(
                        el('div', 'gs-log-item', 'Automatic Repair (' + exp.triggered_by + '): ' + exp.reason)
                    );
                });
            }
        }

        // Step 4: Responsive Split Layout for 9:16 Portrait vs 16:9 Cinema
        const master = result.master_video || {};
        const step4Layout = document.getElementById('gs-step4-layout');
        const isPortrait = (master.aspect_ratio || result.aspect_ratio || '9:16') === '9:16';
        if (step4Layout) {
            step4Layout.classList.toggle('is-portrait', isPortrait);
        }

        const masterTitle = document.getElementById('gs-master-title');
        const masterMeta = document.getElementById('gs-master-meta');
        const masterVideo = document.getElementById('gs-master-video');
        const downloadBtn = document.getElementById('gs-btn-download-master');

        if (masterTitle) {
            masterTitle.textContent = master.title || (result.campaign_name + ' (' + result.aspect_ratio + ' Master)');
        }
        if (master.video_url && masterVideo) {
            masterVideo.src = master.video_url;
            masterVideo.load();
            if (downloadBtn) {
                downloadBtn.href = master.video_url;
                downloadBtn.setAttribute('download', master.filename || 'marketing_studio_master.mp4');
                downloadBtn.classList.remove('hidden');
            }
            if (masterMeta) {
                const kb = master.size_bytes ? Math.round(master.size_bytes / 1024) + ' KB' : 'MP4';
                const dims = master.width && master.height ? (master.width + 'x' + master.height) : result.aspect_ratio;
                const dur = master.duration_sec ? (master.duration_sec + 's') : '';
                const audLabel = master.audio_engine === 'omni_12_lipsync_lipsync_per_beat_tts'
                    ? 'Per-Beat TTS (-16 LUFS)'
                    : (master.audio_engine === 'gemini_3.8_flash_tts'
                        ? 'Gemini 3.8 TTS (-16 LUFS)'
                        : (master.has_audio ? 'AAC Stereo Audio' : 'Video Only'));
                const lipsyncMasterLabel = (Number(master.lipsync_beats_count) > 0) ? 'Lip-Sync Synced' : '';
                const spMasterName = result.presenter_name || (result.presenter_id ? getPresenterNameById(result.presenter_id) : '');
                const spMasterLabel = spMasterName ? ('Spokesperson: ' + spMasterName + ' (Cloned Voice + Omni 1.2 Flash)') : '';
                const capLabel = master.captions_burned ? 'Kinetic Captions' : '';
                const xfadeLabel = Array.isArray(master.transitions_used) && master.transitions_used.length > 0
                    ? ('xfade: ' + master.transitions_used.join('/'))
                    : '';
                const auditLabel = result.visual_inspection_performed
                    ? 'Live Pixel Audit'
                    : 'Offline Probe (No Pixel Audit)';
                masterMeta.textContent = [dims, dur, audLabel, lipsyncMasterLabel, spMasterLabel, capLabel, xfadeLabel, auditLabel, kb]
                    .filter(Boolean)
                    .join(' | ');
            }
        } else {
            if (downloadBtn) downloadBtn.classList.add('hidden');
            if (masterMeta) {
                masterMeta.textContent = 'Metadata-only dry run complete (select Live Google or Draft Preview to generate MP4 files).';
            }
        }

        // Step 4: Decision 1 Marketing Benchmark Scorecard
        const kpiOverall = document.getElementById('gs-kpi-score');
        const kpiStatus = document.getElementById('gs-kpi-status');
        const kpiCache = document.getElementById('gs-kpi-cache');
        const kpiRepairs = document.getElementById('gs-kpi-repairs');
        if (kpiOverall) kpiOverall.textContent = (result.overall_score_pct || 0) + '%';
        if (kpiStatus) kpiStatus.textContent = result.all_benchmarks_passed ? 'ALL PASSED' : 'NEEDS REVIEW';
        if (kpiCache) kpiCache.textContent = (result.cache_hit_rate_pct || 0) + '%';
        if (kpiRepairs) kpiRepairs.textContent = String(result.expansion_count || 0);

        const criteriaGrid = document.getElementById('gs-criteria-grid');
        if (criteriaGrid) {
            clearChildren(criteriaGrid);
            const firstBeat = (result.beats || [])[0];
            const criteria = (firstBeat && firstBeat.criteria) || [];
            const agg = {};
            (result.beats || []).forEach((b) => {
                (b.criteria || []).forEach((c) => {
                    if (!agg[c.key]) agg[c.key] = { label: c.label, sum: 0, count: 0 };
                    agg[c.key].sum += Number(c.score_pct || 0);
                    agg[c.key].count += 1;
                });
            });
            const keys = Object.keys(agg);
            const rows = keys.length > 0
                ? keys.map((k) => ({
                    label: agg[k].label,
                    score_pct: Math.round((agg[k].sum / agg[k].count) * 10) / 10,
                }))
                : criteria;

            rows.forEach((item) => {
                const row = el('div', 'gs-criterion-row');
                const head = el('div', 'gs-criterion-head');
                head.appendChild(el('span', '', item.label));
                head.appendChild(el('span', '', item.score_pct + '%'));
                row.appendChild(head);

                const track = el('div', 'gs-bar-track');
                const fill = el('div', item.score_pct >= 85 ? 'gs-bar-fill' : 'gs-bar-fill gs-bar-fill-warn');
                fill.style.width = Math.max(4, Math.min(100, item.score_pct)) + '%';
                track.appendChild(fill);
                row.appendChild(track);
                criteriaGrid.appendChild(row);
            });
        }
        notifyStateChange('result');
    }

    async function runGuidedBenchmarkPipeline(opts) {
        if (isRunningPipeline) return null;

        const brief = readBriefFromDom();
        if (!brief.campaign_name) {
            showValidationError('Please enter a Campaign Name before generating a benchmark video.');
            if (currentMode === 'guided') setGuidedStep(1);
            return null;
        }
        const cleanedBeats = editableBeats.filter((b) => String(b.script || '').trim().length > 0);
        if (cleanedBeats.length === 0) {
            showValidationError('Add at least one storyboard beat with a visual direction before generating.');
            if (currentMode === 'guided') setGuidedStep(2);
            return null;
        }
        showValidationError('');

        isRunningPipeline = true;
        notifyStateChange('running_start');

        const runBtn = document.getElementById('gs-btn-run-pipeline');
        const step2RunBtn = document.getElementById('gs-btn-step2-run');
        const statusBanner = document.getElementById('gs-run-status');
        const renderMode = (opts && opts.render_mode) || brief.render_mode;
        const postProd = (opts && opts.postprod) || brief.postprod;
        const isLiveGoogle = renderMode === 'live_google';
        const shouldRenderMedia = (opts && typeof opts.render_media === 'boolean') ? opts.render_media : true;
        const enableCaptions = postProd !== 'clean_cut';
        const enableTts = postProd === 'full_2026';

        if (runBtn) runBtn.disabled = true;
        if (step2RunBtn) step2RunBtn.disabled = true;
        if (statusBanner) {
            statusBanner.textContent = isLiveGoogle
                ? 'Generating live 4-model ad (NB3 keyframes -> Omni 1.2 motion -> Decision 1 -> xfade + Captions + Gemini TTS)...'
                : 'Rendering Storyboard Draft Preview (safe-zone plates + xfade cuts + kinetic captions)...';
        }

        try {
            const payload = {
                campaign_name: brief.campaign_name,
                audience: brief.audience,
                goal: brief.goal,
                brand_rules: brief.brand_rules,
                aspect_ratio: brief.aspect_ratio,
                pass_threshold: brief.pass_threshold,
                max_repair_rounds: brief.max_repair_rounds,
                live_media: isLiveGoogle,
                render_media: shouldRenderMedia,
                enable_captions: enableCaptions,
                enable_tts: enableTts,
                presenter_id: brief.presenter_id || '',
                beats: cleanedBeats.map((b) => Object.assign({}, b, {
                    lipsync_mode: b.lipsync_mode || 'auto',
                })),
            };
            if (opts && opts.simulated_beat_scores) {
                payload.simulated_beat_scores = opts.simulated_beat_scores;
            }
            const resp = await fetch('/api/studio/dag/video-benchmark-pipeline', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(payload),
            });
            const data = await resp.json();
            if (!resp.ok) {
                throw new Error(data.detail || 'Pipeline execution failed');
            }
            renderPipelineResults(data);
            if (!opts || opts.stayInGraph !== true) {
                if (currentMode === 'guided') setGuidedStep(4);
            }
            if (statusBanner) {
                const masterTag = (data.master_video && data.master_video.video_url)
                    ? (' | Master MP4: ' + data.master_video.filename)
                    : '';
                statusBanner.textContent =
                    'Verified: ' + data.overall_score_pct + '% across ' + (data.beats || []).length +
                    ' beats | Cache Hit: ' + data.cache_hit_rate_pct + '% | Repairs: ' + data.expansion_count + masterTag;
            }
            return data;
        } catch (err) {
            showValidationError('Run error: ' + err.message);
            if (statusBanner) statusBanner.textContent = 'Run error: ' + err.message;
            notifyStateChange('running_error');
            return null;
        } finally {
            isRunningPipeline = false;
            if (runBtn) runBtn.disabled = false;
            if (step2RunBtn) step2RunBtn.disabled = false;
            notifyStateChange('running_end');
        }
    }

    function bindBriefSyncListeners() {
        [
            'gs-input-campaign',
            'gs-input-audience',
            'gs-input-goal',
            'gs-input-brand',
            'gs-input-aspect',
            'gs-input-threshold',
            'gs-input-render-mode',
            'gs-input-postprod',
            'gs-input-presenter',
        ].forEach((id) => {
            const input = document.getElementById(id);
            if (!input) return;
            const evt = input.tagName === 'SELECT' ? 'change' : 'input';
            input.addEventListener(evt, () => {
                if (id === 'gs-input-presenter') {
                    selectedPresenterId = String(input.value || '').trim();
                }
                if (input.tagName === 'TEXTAREA') autoFitGuidedTextarea(input);
                notifyStateChange('brief');
            });
        });
    }

    function initGuidedStudio() {
        renderEditableBeats();
        bindBriefSyncListeners();

        const params = new URLSearchParams(window.location.search || '');
        const urlMode = params.get('mode');
        const urlSub = params.get('submode');
        const hashVal = String(window.location.hash || '').toLowerCase();
        let savedMode = null;
        let savedSub = null;
        try {
            savedMode = window.localStorage.getItem(STORAGE_KEY);
            savedSub = window.localStorage.getItem(SUBMODE_KEY);
        } catch (_) {
            savedMode = null;
            savedSub = null;
        }
        const initialSub = urlSub === 'funnel' || urlSub === 'dag'
            ? urlSub
            : (savedSub === 'funnel' ? 'funnel' : 'dag');
        currentProSubmode = initialSub;
        document.body.classList.add(initialSub === 'funnel' ? 'pro-submode-funnel' : 'pro-submode-dag');

        const initialMode = (urlMode === 'vault' || hashVal === '#assets-vault')
            ? 'vault'
            : (urlMode === 'graph' || urlMode === 'guided'
                ? urlMode
                : (savedMode === 'graph' || savedMode === 'vault' ? savedMode : 'guided'));
        setStudioViewMode(initialMode, { persist: false, submode: initialSub });
        setGuidedStep(1);
        refreshPresenters();

        window.addEventListener('hashchange', () => {
            if (String(window.location.hash || '').toLowerCase() === '#assets-vault') {
                setStudioViewMode('vault');
            }
        });

        const addBeatBtn = document.getElementById('gs-btn-add-beat');
        if (addBeatBtn) {
            addBeatBtn.addEventListener('click', () => addBeat());
        }
        const syncBeatsBtn = document.getElementById('gs-btn-sync-beats');
        if (syncBeatsBtn) {
            syncBeatsBtn.addEventListener('click', () => syncBeatsFromBrief());
        }
    }

    window.StudioGraphState = {
        getBrief: readBriefFromDom,
        setBrief: applyBriefToDom,
        getBeats: function () { return editableBeats; },
        setBeat: function (idx, patch) {
            if (idx < 0 || idx >= editableBeats.length || !patch) return;
            Object.assign(editableBeats[idx], patch);
            renderEditableBeats();
            notifyStateChange('beats');
        },
        addBeat: addBeat,
        removeBeat: removeBeat,
        moveBeat: moveBeat,
        syncBeatsFromBrief: syncBeatsFromBrief,
        getLastResult: function () { return lastPipelineResult; },
        isRunning: function () { return isRunningPipeline; },
        getPresenters: function () { return enrolledPresenters.slice(); },
        refreshPresenters: refreshPresenters,
        getPresenterName: getPresenterNameById,
        subscribe: function (fn) {
            if (typeof fn === 'function') stateListeners.push(fn);
        },
        runPipeline: runGuidedBenchmarkPipeline,
    };

    window.setStudioViewMode = setStudioViewMode;
    window.setProGraphSubmode = setProGraphSubmode;
    window.setGuidedStep = setGuidedStep;
    window.runGuidedBenchmarkPipeline = runGuidedBenchmarkPipeline;
    window.getGuidedStudioState = function () {
        return {
            mode: currentMode,
            proSubmode: currentProSubmode,
            step: currentStep,
            beatsCount: editableBeats.length,
            isRunning: isRunningPipeline,
            lastResult: lastPipelineResult,
        };
    };

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', initGuidedStudio);
    } else {
        initGuidedStudio();
    }
})();
