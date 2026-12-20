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
 * Pro Graph — ComfyUI-Inspired Interactive 4-Model Video DAG Canvas Controller.
 *
 * Renders and drives the live All-Google 4-Model Benchmark Video DAG:
 *   Col 0: Campaign Brief & Rules (Gemini 4 Continuity Bible)
 *   Col 1: Beat 1..N Locked Keyframes (Nano Banana 3)
 *   Col 2: Beat 1..N Fluid Motion & Benchmark Gate (Gemini Omni 1.2 + Decision 1)
 *   Col 3: Master Stitch & Export (xfade + Kinetic Captions + Gemini 3.8 TTS)
 *
 * Features:
 * - Bidirectional sync with Guided Studio via window.StudioGraphState
 * - 60 FPS pan/drag/wheel-zoom + automatic Auto-Fit on entry (zero clipped nodes)
 * - Clean horizontal cubic-bezier SVG wires across inter-column gutters (0 card cuts)
 * - Click-to-inspect & inline edit any node via the right-hand Node Inspector
 * - Direct "Run Graph" execution with live stage badges, cache hits, & inline MP4 playback
 *
 * Strict DOM hygiene: uses createElement/textContent exclusively (0 innerHTML).
 */
(function () {
    'use strict';

    const SVG_NS = 'http://www.w3.org/2000/svg';
    const COL_X = [44, 412, 774, 1142];
    const NODE_W = { brief: 292, nb3: 286, omni: 292, master: 332 };
    const ROW_GAP = 248;
    const TOP_PAD = 46;

    let panX = 24;
    let panY = 24;
    let zoom = 0.85;
    let selectedNodeId = 'node_brief';
    let isPanning = false;
    let panStartX = 0;
    let panStartY = 0;
    let draggingNodeId = null;
    let dragOffsetX = 0;
    let dragOffsetY = 0;
    let customPositions = {};
    let renderedNodes = [];
    let renderedEdges = [];
    let runningStageIdx = -1;
    let stageTicker = null;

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

    function shortHash(str) {
        let h = 2166136261;
        const s = String(str || '');
        for (let i = 0; i < s.length; i++) {
            h ^= s.charCodeAt(i);
            h = Math.imul(h, 16777619);
        }
        return (h >>> 0).toString(16).padStart(8, '0').slice(0, 8);
    }

    function getState() {
        return window.StudioGraphState || null;
    }

    function applyTransform() {
        const plane = document.getElementById('pro-dag-plane');
        const readout = document.getElementById('pg-zoom-readout');
        if (plane) {
            plane.style.transform = 'translate(' + Math.round(panX) + 'px, ' + Math.round(panY) + 'px) scale(' + zoom.toFixed(3) + ')';
        }
        if (readout) {
            readout.textContent = Math.round(zoom * 100) + '%';
        }
    }

    function buildGraphModel() {
        const st = getState();
        const brief = st ? st.getBrief() : {
            campaign_name: 'Campaign',
            audience: 'Marketers',
            aspect_ratio: '9:16',
            pass_threshold: 0.85,
            render_mode: 'live_google',
            postprod: 'full_2026',
        };
        const beats = st ? st.getBeats() : [];
        const result = st ? st.getLastResult() : null;
        const isRunning = st ? st.isRunning() : false;
        const resultBeats = (result && Array.isArray(result.beats)) ? result.beats : [];

        const nodes = [];
        const edges = [];

        const beatCount = Math.max(1, beats.length);
        const hasMediaResults = resultBeats.some((rb) => rb && (rb.keyframe_url || rb.video_url));
        const rowGap = hasMediaResults
            ? ((brief.aspect_ratio === '9:16') ? 404 : 364)
            : ROW_GAP;
        const estCardH = hasMediaResults ? 290 : 196;
        const totalStackH = (beatCount - 1) * rowGap + estCardH;
        const centerY = TOP_PAD + Math.max(0, Math.round((totalStackH - 220) / 2));

        // Col 0: Campaign Brief & Continuity Bible
        const briefState = isRunning
            ? (runningStageIdx === 0 ? 'running' : 'passed')
            : (result ? 'passed' : 'ready');
        const briefPos = customPositions.node_brief || { x: COL_X[0], y: centerY };
        nodes.push({
            id: 'node_brief',
            kind: 'brief',
            stage: 'Stage 1 · Gemini 4',
            title: 'Campaign Brief & Rules',
            x: briefPos.x,
            y: briefPos.y,
            w: NODE_W.brief,
            state: briefState,
            badgeText: briefState === 'running' ? 'DIRECTING' : (result ? 'LOCKED' : 'READY'),
            hasIn: false,
            hasOut: true,
            brief: brief,
            hash: shortHash(JSON.stringify(brief)),
        });

        // Col 1 (NB3 Keyframes) + Col 2 (Omni 1.2 + Decision 1)
        beats.forEach((beat, idx) => {
            const rowY = TOP_PAD + idx * rowGap;
            const rb = resultBeats[idx] || null;

            const nb3Id = 'node_nb3_' + idx;
            const nb3State = isRunning
                ? (runningStageIdx === 1 ? 'running' : (runningStageIdx > 1 ? 'passed' : 'ready'))
                : (rb ? (rb.cache_hit ? 'cached' : 'passed') : 'ready');
            const nb3Pos = customPositions[nb3Id] || { x: COL_X[1], y: rowY };
            nodes.push({
                id: nb3Id,
                kind: 'nb3',
                beatIndex: idx,
                stage: 'Stage 2 · Nano Banana 3',
                title: 'Beat ' + (idx + 1) + ' Keyframe',
                x: nb3Pos.x,
                y: nb3Pos.y,
                w: NODE_W.nb3,
                state: nb3State,
                badgeText: nb3State === 'running'
                    ? 'RENDERING'
                    : (rb ? (rb.cache_hit ? 'CACHED' : 'LOCKED') : ((beat.duration_seconds || 3) + 's CUT')),
                hasIn: true,
                hasOut: true,
                beat: beat,
                resultBeat: rb,
                brief: brief,
                hash: shortHash(beat.title + '|' + beat.script + '|' + brief.aspect_ratio + '|' + (brief.presenter_id || '')),
            });

            const omniId = 'node_omni_' + idx;
            const omniState = isRunning
                ? (runningStageIdx === 2 ? 'running' : (runningStageIdx > 2 ? 'passed' : 'ready'))
                : (rb ? (rb.cache_hit ? 'cached' : 'passed') : 'ready');
            const omniPos = customPositions[omniId] || { x: COL_X[2], y: rowY };
            nodes.push({
                id: omniId,
                kind: 'omni',
                beatIndex: idx,
                stage: 'Stage 3 · Omni 1.2 + Decision 1',
                title: beat.title || ('Beat ' + (idx + 1) + ' Motion'),
                x: omniPos.x,
                y: omniPos.y,
                w: NODE_W.omni,
                state: omniState,
                badgeText: omniState === 'running'
                    ? 'SCORING'
                    : (rb
                        ? (rb.repaired ? ('REPAIRED ' + rb.overall_score_pct + '%') : ('PASS ' + rb.overall_score_pct + '%'))
                        : 'GATE >= ' + Math.round((brief.pass_threshold || 0.85) * 100) + '%'),
                hasIn: true,
                hasOut: true,
                beat: beat,
                resultBeat: rb,
                brief: brief,
                hash: shortHash(beat.script + '|' + beat.caption + '|' + (beat.duration_seconds || 3) + '|' + (beat.lipsync_mode || 'auto') + '|' + (brief.presenter_id || '')),
            });

            edges.push({
                from: 'node_brief',
                to: nb3Id,
                status: rb && rb.cache_hit ? 'cached' : (rb || runningStageIdx >= 1 ? 'active' : 'idle'),
            });
            edges.push({
                from: nb3Id,
                to: omniId,
                status: rb && rb.repaired
                    ? 'repair'
                    : (rb && rb.cache_hit ? 'cached' : (rb || runningStageIdx >= 2 ? 'active' : 'idle')),
            });
            edges.push({
                from: omniId,
                to: 'node_master',
                status: rb ? 'active' : (runningStageIdx >= 3 ? 'active' : 'idle'),
            });
        });

        // Col 3: Master Stitch & Export
        const masterState = isRunning
            ? (runningStageIdx >= 3 ? 'running' : 'ready')
            : (result && result.master_video && result.master_video.video_url ? 'passed' : 'ready');
        const masterPos = customPositions.node_master || { x: COL_X[3], y: Math.max(TOP_PAD, centerY - 52) };
        nodes.push({
            id: 'node_master',
            kind: 'master',
            stage: 'Stage 4 · xfade + Gemini 3.8 TTS',
            title: 'Master Ad Export',
            x: masterPos.x,
            y: masterPos.y,
            w: NODE_W.master,
            state: masterState,
            badgeText: masterState === 'running'
                ? 'STITCHING'
                : (result ? (result.overall_score_pct + '% PASSED') : (brief.aspect_ratio || '9:16')),
            hasIn: true,
            hasOut: false,
            brief: brief,
            result: result,
        });

        return { nodes, edges, brief, beats, result, isRunning };
    }

    function drawEdges() {
        const svg = document.getElementById('pro-dag-svg');
        if (!svg) return;
        clearChildren(svg);

        const posMap = {};
        renderedNodes.forEach((n) => {
            const cardEl = document.getElementById('pg-card-' + n.id);
            const h = cardEl ? Math.max(120, cardEl.offsetHeight) : 184;
            posMap[n.id] = { x: n.x, y: n.y, w: n.w, h: h };
        });

        renderedEdges.forEach((edge) => {
            const a = posMap[edge.from];
            const b = posMap[edge.to];
            if (!a || !b) return;
            const x1 = a.x + a.w + 2;
            const y1 = a.y + a.h / 2;
            const x2 = b.x - 2;
            const y2 = b.y + b.h / 2;
            const dx = Math.max(36, Math.abs(x2 - x1) * 0.48);

            const path = document.createElementNS(SVG_NS, 'path');
            const d = 'M ' + x1 + ' ' + y1 + ' C ' + (x1 + dx) + ' ' + y1 + ', ' + (x2 - dx) + ' ' + y2 + ', ' + x2 + ' ' + y2;
            path.setAttribute('d', d);
            let cls = 'pg-wire';
            if (edge.status === 'active') cls += ' active';
            else if (edge.status === 'cached') cls += ' cached';
            else if (edge.status === 'repair') cls += ' repair';
            path.setAttribute('class', cls);
            svg.appendChild(path);
        });
    }

    function updateToolbarStatus(model) {
        const statusDot = document.getElementById('pg-status-dot');
        const statusText = document.getElementById('pg-status-text');
        const runBtn = document.getElementById('pg-btn-run-graph');

        if (runBtn) runBtn.disabled = model.isRunning;

        if (statusDot) {
            statusDot.className = 'pg-status-dot' + (model.isRunning ? ' running' : '');
        }
        if (statusText) {
            if (model.isRunning) {
                const labels = [
                    'Stage 1/4: Gemini 4 Continuity Bible...',
                    'Stage 2/4: Nano Banana 3 Locked Keyframes...',
                    'Stage 3/4: Gemini Omni 1.2 + Decision 1 Gate...',
                    'Stage 4/4: xfade Stitch + Captions + Gemini 3.8 TTS...',
                ];
                statusText.textContent = labels[Math.max(0, Math.min(3, runningStageIdx))];
            } else if (model.result) {
                statusText.textContent =
                    model.nodes.length + ' Nodes · Score ' + model.result.overall_score_pct +
                    '% · Cache ' + model.result.cache_hit_rate_pct + '%';
            } else {
                statusText.textContent = model.nodes.length + ' Nodes · ' + model.brief.aspect_ratio + ' · Ready';
            }
        }
    }

    function renderNodeCard(node) {
        const card = el('div', 'pg-node');
        card.id = 'pg-card-' + node.id;
        card.style.left = node.x + 'px';
        card.style.top = node.y + 'px';
        card.style.width = node.w + 'px';

        if (node.id === selectedNodeId) card.classList.add('is-selected');
        if (node.state === 'running') card.classList.add('state-running');
        else if (node.state === 'cached') card.classList.add('state-cached');
        else if (node.state === 'passed') card.classList.add('state-passed');

        if (node.hasIn) card.appendChild(el('div', 'pg-port pg-port-in'));
        if (node.hasOut) card.appendChild(el('div', 'pg-port pg-port-out'));

        const header = el('div', 'pg-node-header');
        const hCopy = el('div', 'pg-node-header-copy');
        hCopy.appendChild(el('span', 'pg-node-stage', node.stage));
        hCopy.appendChild(el('span', 'pg-node-title', node.title));
        header.appendChild(hCopy);

        let badgeCls = 'pg-node-badge';
        if (node.state === 'running') badgeCls += ' running';
        else if (node.state === 'cached') badgeCls += ' cached';
        else if (node.state === 'passed') badgeCls += ' passed';
        header.appendChild(el('span', badgeCls, node.badgeText));

        header.addEventListener('mousedown', (e) => {
            if (e.button !== 0) return;
            e.stopPropagation();
            selectNode(node.id);
            draggingNodeId = node.id;
            const vp = document.getElementById('pro-dag-viewport');
            const rect = vp ? vp.getBoundingClientRect() : { left: 0, top: 0 };
            const worldX = (e.clientX - rect.left - panX) / zoom;
            const worldY = (e.clientY - rect.top - panY) / zoom;
            dragOffsetX = worldX - node.x;
            dragOffsetY = worldY - node.y;
        });
        card.appendChild(header);

        const body = el('div', 'pg-node-body');
        if (node.kind === 'brief') {
            const kv1 = el('div', 'pg-node-kv');
            kv1.appendChild(el('span', '', 'Campaign'));
            kv1.appendChild(el('strong', '', node.brief.campaign_name || 'Untitled'));
            body.appendChild(kv1);

            const kv2 = el('div', 'pg-node-kv');
            kv2.appendChild(el('span', '', 'Format'));
            kv2.appendChild(el('strong', '', node.brief.aspect_ratio + ' · ' + (node.brief.render_mode === 'live_google' ? 'Live 4-Model' : 'Draft')));
            body.appendChild(kv2);

            const kv3 = el('div', 'pg-node-kv');
            kv3.appendChild(el('span', '', 'Audience'));
            kv3.appendChild(el('strong', '', node.brief.audience || 'Performance Marketers'));
            body.appendChild(kv3);

            const stBrief = getState();
            const spId = String(node.brief.presenter_id || '').trim();
            if (spId) {
                const spName = (stBrief && typeof stBrief.getPresenterName === 'function')
                    ? stBrief.getPresenterName(spId)
                    : spId;
                body.appendChild(el('div', 'pg-node-meta', 'Spokesperson: ' + spName + ' (Cloned Voice + Omni 1.2 Flash)'));
            }

            body.appendChild(el('div', 'pg-node-meta', 'Cache key #' + node.hash + ' · Click node to edit brief'));
        } else if (node.kind === 'nb3') {
            if (node.resultBeat && node.resultBeat.keyframe_url) {
                const img = document.createElement('img');
                img.className = 'pg-node-thumb';
                img.src = node.resultBeat.keyframe_url;
                img.alt = node.title;
                body.appendChild(img);
            }
            const excerpt = String(node.beat.script || '').trim();
            body.appendChild(el('div', 'pg-node-meta', excerpt.length > 96 ? (excerpt.slice(0, 93) + '...') : excerpt));

            const footer = el('div', 'pg-node-footer');
            footer.appendChild(el('span', 'pg-node-meta', 'SHA #' + node.hash));
            footer.appendChild(el('span', 'pg-node-meta', (node.beat.duration_seconds || 3) + 's beat'));
            body.appendChild(footer);
        } else if (node.kind === 'omni') {
            if (node.resultBeat && node.resultBeat.video_url) {
                const vid = document.createElement('video');
                vid.className = 'pg-node-video';
                vid.src = node.resultBeat.video_url;
                vid.controls = true;
                vid.muted = true;
                vid.playsInline = true;
                vid.preload = 'metadata';
                if (node.resultBeat.keyframe_url) vid.poster = node.resultBeat.keyframe_url;
                vid.addEventListener('loadedmetadata', () => drawEdges());
                body.appendChild(vid);
            } else {
                const capText = node.beat.caption ? ('"' + node.beat.caption + '"') : 'No caption set';
                body.appendChild(el('div', 'pg-node-meta', 'Caption/TTS: ' + capText));
            }
            const kv = el('div', 'pg-node-kv');
            kv.appendChild(el('span', '', 'Decision 1'));
            kv.appendChild(el('strong', '', node.resultBeat ? (node.resultBeat.overall_score_pct + '% · ' + node.resultBeat.route_action) : 'Pending run'));
            body.appendChild(kv);

            const lsKv = el('div', 'pg-node-kv');
            lsKv.appendChild(el('span', '', 'Lip-Sync'));
            const lsMode = (node.beat && node.beat.lipsync_mode) || 'auto';
            const lsVal = (node.resultBeat && node.resultBeat.lipsync_applied)
                ? 'Omni 1.2 Flash Synced'
                : (lsMode === 'always' ? 'Always On' : (lsMode === 'off' ? 'Off' : 'Auto'));
            lsKv.appendChild(el('strong', '', lsVal));
            body.appendChild(lsKv);

            const rbSpName = node.resultBeat && (node.resultBeat.presenter_name || node.resultBeat.presenter_id);
            if (rbSpName) {
                const stOmni = getState();
                const displaySp = node.resultBeat.presenter_name ||
                    ((stOmni && typeof stOmni.getPresenterName === 'function') ? stOmni.getPresenterName(rbSpName) : rbSpName);
                body.appendChild(el('div', 'pg-node-meta', 'Spokesperson: ' + displaySp + ' (Cloned Voice + Omni 1.2 Flash)'));
            }
        } else if (node.kind === 'master') {
            const master = (node.result && node.result.master_video) || null;
            if (master && master.video_url) {
                const vid = document.createElement('video');
                vid.id = 'pg-master-video';
                vid.className = 'pg-node-video' + ((master.aspect_ratio || node.brief.aspect_ratio) === '9:16' ? ' is-portrait' : '');
                vid.src = master.video_url;
                vid.controls = true;
                vid.playsInline = true;
                vid.preload = 'metadata';
                vid.addEventListener('loadedmetadata', () => drawEdges());
                body.appendChild(vid);

                const kv = el('div', 'pg-node-kv');
                kv.appendChild(el('span', '', 'Output'));
                kv.appendChild(el('strong', '', (master.width + 'x' + master.height) + ' · ' + master.duration_sec + 's'));
                body.appendChild(kv);

                const footer = el('div', 'pg-node-footer');
                footer.appendChild(el('span', 'pg-node-meta', 'xfade + Captions + TTS'));
                const dl = el('a', 'pg-download-btn', 'Download MP4');
                dl.id = 'pg-btn-download-master';
                dl.href = master.video_url;
                dl.setAttribute('download', master.filename || 'pro_graph_master.mp4');
                footer.appendChild(dl);
                body.appendChild(footer);
            } else {
                body.appendChild(el('div', 'pg-node-meta', 'Stitches all passing Omni 1.2 beats with xfade transitions, sound-off kinetic captions, and Gemini 3.8 TTS (-16 LUFS).'));
                const kv = el('div', 'pg-node-kv');
                kv.appendChild(el('span', '', 'Target Pack'));
                kv.appendChild(el('strong', '', node.brief.aspect_ratio + ' · 2026 ABCD'));
                body.appendChild(kv);
            }
        }

        card.appendChild(body);
        card.addEventListener('click', (e) => {
            e.stopPropagation();
            selectNode(node.id);
        });
        return card;
    }

    function renderInspector() {
        const titleEl = document.getElementById('pg-inspector-title');
        const bodyEl = document.getElementById('pg-inspector-body');
        if (!bodyEl) return;
        clearChildren(bodyEl);

        const st = getState();
        if (!st) return;
        const node = renderedNodes.find((n) => n.id === selectedNodeId) || renderedNodes[0];
        if (!node) return;

        if (titleEl) titleEl.textContent = 'Inspector: ' + node.title;

        if (node.kind === 'brief') {
            const brief = st.getBrief();
            const addInput = (labelText, id, value, key, isTextarea) => {
                const f = el('div', 'pg-field');
                f.appendChild(el('label', '', labelText));
                const inp = el(isTextarea ? 'textarea' : 'input', isTextarea ? 'pg-textarea' : 'pg-input');
                inp.id = id;
                if (!isTextarea) inp.type = 'text';
                inp.value = value || '';
                inp.addEventListener('input', (e) => {
                    const patch = {};
                    patch[key] = e.target.value;
                    st.setBrief(patch);
                });
                f.appendChild(inp);
                bodyEl.appendChild(f);
            };

            addInput('Campaign Name', 'pg-insp-campaign', brief.campaign_name, 'campaign_name', false);
            addInput('Target Audience', 'pg-insp-audience', brief.audience, 'audience', false);
            addInput('Conversion Goal', 'pg-insp-goal', brief.goal, 'goal', false);
            addInput('Brand & Benchmark Rules', 'pg-insp-brand', brief.brand_rules, 'brand_rules', true);

            const aspectField = el('div', 'pg-field');
            aspectField.appendChild(el('label', '', 'Aspect Ratio'));
            const aspectSel = el('select', 'pg-select');
            aspectSel.id = 'pg-insp-aspect';
            [['9:16', '9:16 Vertical (Shorts / Reels / TikTok)'], ['16:9', '16:9 Landscape (YouTube / Demand Gen)']].forEach((pair) => {
                const o = document.createElement('option');
                o.value = pair[0];
                o.textContent = pair[1];
                if (brief.aspect_ratio === pair[0]) o.selected = true;
                aspectSel.appendChild(o);
            });
            aspectSel.addEventListener('change', (e) => st.setBrief({ aspect_ratio: e.target.value }));
            aspectField.appendChild(aspectSel);
            bodyEl.appendChild(aspectField);

            const modeField = el('div', 'pg-field');
            modeField.appendChild(el('label', '', 'Render Engine'));
            const modeSel = el('select', 'pg-select');
            modeSel.id = 'pg-insp-engine';
            [
                ['live_google', 'Live Google 4-Model Ad (NB3 + Omni 1.2 + Decision 1 + TTS)'],
                ['fast_studio', 'Storyboard Draft Preview (Instant Wireframe)'],
            ].forEach((pair) => {
                const o = document.createElement('option');
                o.value = pair[0];
                o.textContent = pair[1];
                if (brief.render_mode === pair[0]) o.selected = true;
                modeSel.appendChild(o);
            });
            modeSel.addEventListener('change', (e) => st.setBrief({ render_mode: e.target.value }));
            modeField.appendChild(modeSel);
            bodyEl.appendChild(modeField);

            const presField = el('div', 'pg-field');
            presField.appendChild(el('label', '', 'Talking Presenter / Spokesperson'));
            const presWrap = el('div', 'pg-presenter-picker-row');
            const presSel = el('select', 'pg-select');
            presSel.id = 'pg-insp-presenter';
            const defaultOpt = document.createElement('option');
            defaultOpt.value = '';
            defaultOpt.textContent = 'AI Presenter (Auto)';
            presSel.appendChild(defaultOpt);
            const presList = (typeof st.getPresenters === 'function') ? st.getPresenters() : [];
            const curPid = String(brief.presenter_id || '').trim();
            presList.forEach((p) => {
                const pid = String(p.presenter_id || '').trim();
                if (!pid) return;
                const o = document.createElement('option');
                o.value = pid;
                const label = String(p.display_name || p.name || pid);
                o.textContent = p.role ? (label + ' — ' + p.role) : label;
                if (curPid === pid) o.selected = true;
                presSel.appendChild(o);
            });
            if (curPid && !presList.some((p) => String(p.presenter_id || '') === curPid)) {
                const fallbackOpt = document.createElement('option');
                fallbackOpt.value = curPid;
                fallbackOpt.textContent = curPid;
                fallbackOpt.selected = true;
                presSel.appendChild(fallbackOpt);
            }
            presSel.addEventListener('change', (e) => st.setBrief({ presenter_id: e.target.value || '' }));
            presWrap.appendChild(presSel);

            const recJumpBtn = el('button', 'pg-btn-secondary', 'Record Yourself ->');
            recJumpBtn.type = 'button';
            recJumpBtn.id = 'pg-insp-btn-record-spokesperson';
            recJumpBtn.addEventListener('click', () => {
                if (typeof window.setStudioViewMode === 'function') {
                    window.setStudioViewMode('vault');
                }
            });
            presWrap.appendChild(recJumpBtn);
            presField.appendChild(presWrap);
            bodyEl.appendChild(presField);

            bodyEl.appendChild(el('div', 'pg-inspector-banner', 'Changes sync live with Guided Studio. Editing only 1 beat reuses cached keyframes and clips for untouched beats.'));
        } else if (node.kind === 'nb3' || node.kind === 'omni') {
            const idx = node.beatIndex;
            const beat = st.getBeats()[idx];
            if (!beat) return;

            const tField = el('div', 'pg-field');
            tField.appendChild(el('label', '', 'Beat Title'));
            const tInp = el('input', 'pg-input');
            tInp.id = 'pg-insp-beat-title';
            tInp.type = 'text';
            tInp.value = beat.title || '';
            tInp.addEventListener('input', (e) => st.setBeat(idx, { title: e.target.value }));
            tField.appendChild(tInp);
            bodyEl.appendChild(tField);

            const sField = el('div', 'pg-field');
            sField.appendChild(el('label', '', 'Visual Direction (NB3 + Omni 1.2)'));
            const sInp = el('textarea', 'pg-textarea');
            sInp.id = 'pg-insp-beat-script';
            sInp.value = beat.script || '';
            sInp.addEventListener('input', (e) => st.setBeat(idx, { script: e.target.value }));
            sField.appendChild(sInp);
            bodyEl.appendChild(sField);

            const cField = el('div', 'pg-field');
            cField.appendChild(el('label', '', 'On-Screen Caption & Gemini TTS Line'));
            const cInp = el('input', 'pg-input');
            cInp.id = 'pg-insp-beat-caption';
            cInp.type = 'text';
            cInp.value = beat.caption || '';
            cInp.addEventListener('input', (e) => st.setBeat(idx, { caption: e.target.value }));
            cField.appendChild(cInp);
            bodyEl.appendChild(cField);

            const dField = el('div', 'pg-field');
            dField.appendChild(el('label', '', 'Cut Duration'));
            const dSel = el('select', 'pg-select');
            dSel.id = 'pg-insp-beat-duration';
            [2, 3, 4, 5, 6, 8].forEach((secs) => {
                const o = document.createElement('option');
                o.value = String(secs);
                o.textContent = secs + 's cut';
                if (Number(beat.duration_seconds || 3) === secs) o.selected = true;
                dSel.appendChild(o);
            });
            dSel.addEventListener('change', (e) => st.setBeat(idx, { duration_seconds: Number(e.target.value) || 3 }));
            dField.appendChild(dSel);
            bodyEl.appendChild(dField);

            const lsField = el('div', 'pg-field');
            lsField.appendChild(el('label', '', 'Lip-Sync'));
            const lsSel = el('select', 'pg-select');
            lsSel.id = 'pg-insp-beat-lipsync';
            const curLs = beat.lipsync_mode || 'auto';
            [
                ['auto', 'Auto (Talking Shots)'],
                ['always', 'Always On (Omni 1.2 Flash)'],
                ['off', 'Off (Standard Motion)'],
            ].forEach((pair) => {
                const o = document.createElement('option');
                o.value = pair[0];
                o.textContent = pair[1];
                if (curLs === pair[0]) o.selected = true;
                lsSel.appendChild(o);
            });
            lsSel.addEventListener('change', (e) => st.setBeat(idx, { lipsync_mode: e.target.value || 'auto' }));
            lsField.appendChild(lsSel);
            bodyEl.appendChild(lsField);

            if (node.resultBeat && Array.isArray(node.resultBeat.criteria)) {
                const auditTag = node.resultBeat.judge_mode === 'vertex_vlm_multimodal_critic'
                    ? ('Pixel Audit (' + (node.resultBeat.judge_model_used || 'gemini-4-neon') + ')')
                    : (node.resultBeat.visual_inspection_performed ? 'Decision 1 Live' : 'Offline Probe');
                bodyEl.appendChild(el('strong', '', auditTag + ' Beat Rubric (' + node.resultBeat.overall_score_pct + '%)'));
                if (node.resultBeat.visual_critique) {
                    bodyEl.appendChild(el('div', 'pg-inspector-banner', node.resultBeat.visual_critique));
                }
                const list = el('div', 'pg-rubric-list');
                node.resultBeat.criteria.forEach((c) => {
                    const row = el('div', 'pg-rubric-row');
                    row.appendChild(el('span', '', c.label));
                    row.appendChild(el('strong', '', c.score_pct + '%'));
                    list.appendChild(row);
                });
                bodyEl.appendChild(list);
            }

            if (st.getBeats().length > 1) {
                const remBtn = el('button', 'pg-btn-secondary', 'Remove Beat ' + (idx + 1) + ' from Graph');
                remBtn.type = 'button';
                remBtn.id = 'pg-insp-btn-remove-beat';
                remBtn.addEventListener('click', () => {
                    selectedNodeId = 'node_brief';
                    customPositions = {};
                    st.removeBeat(idx);
                    renderProDag({ autoFit: true });
                });
                bodyEl.appendChild(remBtn);
            }
        } else if (node.kind === 'master') {
            const res = node.result;
            if (!res) {
                bodyEl.appendChild(el('div', 'pg-inspector-banner', 'Click "Run Graph" in the top bar to execute all 4 Google model stages and stitch the master MP4 directly inside this node.'));
            } else {
                const auditBanner = res.visual_inspection_performed ? 'Live Pixel Audit' : 'Offline Probe';
                bodyEl.appendChild(el('div', 'pg-inspector-banner',
                    'Campaign: ' + res.campaign_name + ' | ' + auditBanner + ': ' + res.overall_score_pct +
                    '% | Cache Hit: ' + res.cache_hit_rate_pct + '% | Repairs: ' + res.expansion_count
                ));
                const firstBeat = (res.beats || [])[0];
                if (firstBeat && Array.isArray(firstBeat.criteria)) {
                    bodyEl.appendChild(el('strong', '', '8-Benchmark Rubric Averages'));
                    const list = el('div', 'pg-rubric-list');
                    firstBeat.criteria.forEach((c) => {
                        const row = el('div', 'pg-rubric-row');
                        row.appendChild(el('span', '', c.label));
                        row.appendChild(el('strong', '', c.score_pct + '%'));
                        list.appendChild(row);
                    });
                    bodyEl.appendChild(list);
                }
            }
        }
    }

    function selectNode(nodeId) {
        selectedNodeId = nodeId;
        document.querySelectorAll('#pro-dag-nodes .pg-node').forEach((elCard) => {
            elCard.classList.toggle('is-selected', elCard.id === 'pg-card-' + nodeId);
        });
        renderInspector();
    }

    function fitProDagToViewport() {
        const vp = document.getElementById('pro-dag-viewport');
        if (!vp || renderedNodes.length === 0) return;
        const vw = vp.clientWidth;
        const vh = vp.clientHeight;
        if (vw < 100 || vh < 100) return;

        let minX = Infinity;
        let minY = Infinity;
        let maxX = -Infinity;
        let maxY = -Infinity;

        renderedNodes.forEach((n) => {
            const cardEl = document.getElementById('pg-card-' + n.id);
            const h = cardEl ? Math.max(150, cardEl.offsetHeight) : 200;
            minX = Math.min(minX, n.x);
            minY = Math.min(minY, n.y);
            maxX = Math.max(maxX, n.x + n.w);
            maxY = Math.max(maxY, n.y + h);
        });

        const contentW = Math.max(400, maxX - minX);
        const contentH = Math.max(300, maxY - minY);
        const pad = 34;
        const sx = (vw - pad * 2) / contentW;
        const sy = (vh - pad * 2) / contentH;
        zoom = Math.max(0.45, Math.min(1.0, Math.min(sx, sy)));
        panX = Math.round((vw - contentW * zoom) / 2 - minX * zoom);
        panY = Math.round((vh - contentH * zoom) / 2 - minY * zoom);
        applyTransform();
    }

    function renderProDag(opts) {
        const nodesLayer = document.getElementById('pro-dag-nodes');
        if (!nodesLayer) return;

        const model = buildGraphModel();
        renderedNodes = model.nodes;
        renderedEdges = model.edges;

        clearChildren(nodesLayer);
        renderedNodes.forEach((n) => {
            nodesLayer.appendChild(renderNodeCard(n));
        });

        updateToolbarStatus(model);
        if (!opts || opts.skipInspector !== true) {
            renderInspector();
        }
        window.requestAnimationFrame(() => {
            drawEdges();
            if (opts && opts.autoFit) {
                fitProDagToViewport();
            }
        });
    }

    async function runGraphFromProMode() {
        const st = getState();
        if (!st || st.isRunning()) return null;

        runningStageIdx = 0;
        renderProDag({ skipInspector: true });
        if (stageTicker) clearInterval(stageTicker);
        stageTicker = setInterval(() => {
            if (!st.isRunning()) {
                clearInterval(stageTicker);
                stageTicker = null;
                return;
            }
            if (runningStageIdx < 3) {
                runningStageIdx += 1;
                renderProDag({ skipInspector: true });
            }
        }, 14000);

        const data = await st.runPipeline({ stayInGraph: true });
        if (stageTicker) {
            clearInterval(stageTicker);
            stageTicker = null;
        }
        runningStageIdx = -1;
        if (data) {
            customPositions = {};
            selectedNodeId = 'node_master';
        }
        renderProDag({ autoFit: true });
        return data;
    }

    function zoomAroundViewportCenter(delta) {
        const vp = document.getElementById('pro-dag-viewport');
        const prevZoom = zoom;
        const nextZoom = Math.max(0.4, Math.min(1.5, prevZoom + delta));
        if (vp && Math.abs(nextZoom - prevZoom) > 0.001) {
            const cx = vp.clientWidth / 2;
            const cy = vp.clientHeight / 2;
            const wx = (cx - panX) / prevZoom;
            const wy = (cy - panY) / prevZoom;
            zoom = nextZoom;
            panX = Math.round(cx - wx * zoom);
            panY = Math.round(cy - wy * zoom);
        } else {
            zoom = nextZoom;
        }
        applyTransform();
    }

    function focusNode(nodeId, targetZoom) {
        const vp = document.getElementById('pro-dag-viewport');
        const node = renderedNodes.find((n) => n.id === nodeId);
        if (!vp || !node) return;
        const cardEl = document.getElementById('pg-card-' + node.id);
        const h = cardEl ? Math.max(160, cardEl.offsetHeight) : 220;
        zoom = Math.max(0.5, Math.min(1.4, Number(targetZoom) || 1.15));
        const cx = node.x + node.w / 2;
        const cy = node.y + h / 2;
        panX = Math.round(vp.clientWidth / 2 - cx * zoom);
        panY = Math.round(vp.clientHeight / 2 - cy * zoom);
        applyTransform();
    }

    function bindCanvasInteractions() {
        const vp = document.getElementById('pro-dag-viewport');
        if (!vp) return;

        vp.addEventListener('mousedown', (e) => {
            if (e.button !== 0) return;
            if (e.target.closest('.pg-node')) return;
            isPanning = true;
            vp.classList.add('is-panning');
            panStartX = e.clientX - panX;
            panStartY = e.clientY - panY;
        });

        window.addEventListener('mousemove', (e) => {
            if (isPanning) {
                panX = e.clientX - panStartX;
                panY = e.clientY - panStartY;
                applyTransform();
            } else if (draggingNodeId) {
                const rect = vp.getBoundingClientRect();
                const worldX = Math.max(12, Math.round((e.clientX - rect.left - panX) / zoom - dragOffsetX));
                const worldY = Math.max(12, Math.round((e.clientY - rect.top - panY) / zoom - dragOffsetY));
                customPositions[draggingNodeId] = { x: worldX, y: worldY };
                const nodeObj = renderedNodes.find((n) => n.id === draggingNodeId);
                if (nodeObj) {
                    nodeObj.x = worldX;
                    nodeObj.y = worldY;
                    const cardEl = document.getElementById('pg-card-' + draggingNodeId);
                    if (cardEl) {
                        cardEl.style.left = worldX + 'px';
                        cardEl.style.top = worldY + 'px';
                    }
                    drawEdges();
                }
            }
        });

        window.addEventListener('mouseup', () => {
            isPanning = false;
            draggingNodeId = null;
            vp.classList.remove('is-panning');
        });

        vp.addEventListener('wheel', (e) => {
            e.preventDefault();
            const delta = e.deltaY < 0 ? 0.08 : -0.08;
            zoom = Math.max(0.4, Math.min(1.5, zoom + delta));
            applyTransform();
        }, { passive: false });

        const btnZoomOut = document.getElementById('pg-btn-zoom-out');
        const btnZoomIn = document.getElementById('pg-btn-zoom-in');
        const btnFit = document.getElementById('pg-btn-fit');
        const btnReset = document.getElementById('pg-btn-auto-layout');
        const btnAddBeat = document.getElementById('pg-btn-add-beat');
        const btnRun = document.getElementById('pg-btn-run-graph');

        if (btnZoomOut) btnZoomOut.addEventListener('click', () => zoomAroundViewportCenter(-0.1));
        if (btnZoomIn) btnZoomIn.addEventListener('click', () => zoomAroundViewportCenter(0.1));
        if (btnFit) btnFit.addEventListener('click', () => fitProDagToViewport());
        if (btnReset) btnReset.addEventListener('click', () => { customPositions = {}; renderProDag({ autoFit: true }); });
        if (btnAddBeat) {
            btnAddBeat.addEventListener('click', () => {
                const st = getState();
                if (!st) return;
                const newIdx = st.addBeat();
                selectedNodeId = 'node_nb3_' + newIdx;
                customPositions = {};
                renderProDag({ autoFit: true });
            });
        }
        if (btnRun) btnRun.addEventListener('click', () => runGraphFromProMode());

        window.addEventListener('resize', () => {
            if (document.body.classList.contains('studio-mode-graph') &&
                document.body.classList.contains('pro-submode-dag')) {
                fitProDagToViewport();
            }
        });
    }

    function initProGraphDag() {
        bindCanvasInteractions();
        const st = getState();
        if (st) {
            st.subscribe((reason) => {
                const skipInsp = (reason === 'brief' || reason === 'beats') &&
                    document.activeElement &&
                    document.activeElement.closest('#pg-inspector');
                renderProDag({ skipInspector: Boolean(skipInsp) });
            });
        }
        renderProDag({ autoFit: true });
    }

    window.ProGraphDag = {
        render: renderProDag,
        fit: fitProDagToViewport,
        focusNode: focusNode,
        selectNode: selectNode,
        runGraph: runGraphFromProMode,
        onActivate: function () {
            renderProDag({ autoFit: true });
        },
        getNodes: function () {
            return renderedNodes.map((n) => ({ id: n.id, kind: n.kind, x: n.x, y: n.y, state: n.state }));
        },
    };

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', initProGraphDag);
    } else {
        initProGraphDag();
    }
})();
