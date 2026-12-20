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

    var MAX_UI_LOGS = 250;
    var state = {
        lastSeq: 0,
        drawerOpen: false,
        activeTab: 'logs',
        logs: [],
        nodes: {},
        activeRunId: null,
        runs: [],
        profile: (typeof window !== 'undefined' && window.localStorage && window.localStorage.getItem('ams_compute_profile')) || 'Balanced_Production',
        progressWatchers: {},
        eventSource: null,
        pollTimer: null,
        healthData: null
    };

    if (typeof window !== 'undefined') {
        window.AMS_COMPUTE_PROFILE = state.profile;
    }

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

    function updateProgressWatchers() {
        Object.keys(state.progressWatchers).forEach(function (nodeId) {
            var watcher = state.progressWatchers[nodeId];
            var nodeInfo = state.nodes[nodeId];
            if (!watcher || !nodeInfo) return;
            var pct = typeof nodeInfo.progress_pct === 'number' ? Math.max(10, Math.min(100, nodeInfo.progress_pct)) : 15;
            if (watcher.barEl) {
                watcher.barEl.style.width = pct + '%';
            }
            if (watcher.txtEl && nodeInfo.logs && nodeInfo.logs.length > 0) {
                var latest = nodeInfo.logs[nodeInfo.logs.length - 1];
                if (latest && latest.message) {
                    watcher.txtEl.textContent = latest.message;
                }
            }
        });
    }

    if (typeof window !== 'undefined') {
        window.amsTelemetryStart = function (nodeId, defaultLabel, barEl, txtEl) {
            var id = String(nodeId || 'scripts');
            state.progressWatchers[id] = { barEl: barEl || null, txtEl: txtEl || null };
            if (barEl) {
                barEl.style.width = '18%';
            }
            if (txtEl && defaultLabel) {
                txtEl.textContent = String(defaultLabel);
            }
        };

        window.amsTelemetryDone = function (nodeId, barEl, txtEl, finalLabel) {
            var id = String(nodeId || 'scripts');
            delete state.progressWatchers[id];
            if (barEl) {
                barEl.style.width = '100%';
            }
            if (txtEl && finalLabel) {
                txtEl.textContent = String(finalLabel);
            }
        };
    }

    var refs = {};

    function setDotState(mode) {
        if (!refs.dot) return;
        refs.dot.classList.remove('is-running', 'is-error');
        if (mode === 'RUNNING') {
            refs.dot.classList.add('is-running');
        } else if (mode === 'ERROR') {
            refs.dot.classList.add('is-error');
        }
    }

    function renderLogsList() {
        var box = refs.logsList;
        if (!box) return;
        var filterVal = refs.nodeFilter ? refs.nodeFilter.value : 'ALL';
        clearChildren(box);

        var filtered = state.logs.filter(function (entry) {
            return filterVal === 'ALL' || entry.node_id === filterVal;
        });

        if (filtered.length === 0) {
            box.appendChild(el('div', 'ams-log-entry', 'Waiting for pipeline execution telemetry...'));
            return;
        }

        filtered.slice(-120).forEach(function (entry) {
            var row = el('div', 'ams-log-entry');
            var header = '#' + (entry.seq || '-') + ' [' + (entry.node_id || 'studio') + '] ' + (entry.state || 'RUNNING');
            if (entry.model) {
                header += ' · ' + entry.model;
            }
            row.appendChild(el('div', 'ams-log-meta', header));
            row.appendChild(el('div', null, entry.message || ''));
            if (entry.thought_summary) {
                row.appendChild(el('div', 'ams-log-thought', entry.thought_summary));
            }
            box.appendChild(row);
        });
        box.scrollTop = box.scrollHeight;
    }

    function refreshNodeFilterOptions() {
        var sel = refs.nodeFilter;
        if (!sel) return;
        var current = sel.value || 'ALL';
        var keys = Object.keys(state.nodes).sort();
        clearChildren(sel);
        var optAll = el('option', null, 'All Nodes');
        optAll.value = 'ALL';
        sel.appendChild(optAll);
        keys.forEach(function (k) {
            var o = el('option', null, k);
            o.value = k;
            sel.appendChild(o);
        });
        sel.value = keys.indexOf(current) >= 0 ? current : 'ALL';
    }

    function ingestSnapshotPayload(data) {
        if (!data || typeof data !== 'object') return;
        if (typeof data.seq === 'number' && data.seq > state.lastSeq) {
            state.lastSeq = data.seq;
        }
        if (data.nodes && typeof data.nodes === 'object') {
            state.nodes = data.nodes;
            var runningNode = null;
            var errorNode = null;
            Object.keys(data.nodes).forEach(function (k) {
                var n = data.nodes[k];
                if (!n) return;
                if (n.state === 'RUNNING') runningNode = n;
                if (n.state === 'ERROR') errorNode = n;
                if (Array.isArray(n.logs)) {
                    n.logs.forEach(function (lg) {
                        var exists = state.logs.some(function (x) { return x.seq === lg.seq && x.node_id === lg.node_id; });
                        if (!exists) {
                            state.logs.push(lg);
                        }
                    });
                }
            });
            state.logs.sort(function (a, b) { return (a.seq || 0) - (b.seq || 0); });
            if (state.logs.length > MAX_UI_LOGS) {
                state.logs = state.logs.slice(-MAX_UI_LOGS);
            }
            if (runningNode) {
                setDotState('RUNNING');
                if (refs.statusText) {
                    refs.statusText.textContent = (runningNode.node_id || 'Node') + ': ' + (runningNode.progress_pct || 0) + '%';
                }
            } else if (errorNode) {
                setDotState('ERROR');
                if (refs.statusText) {
                    refs.statusText.textContent = (errorNode.node_id || 'Node') + ' Error';
                }
            } else {
                setDotState('IDLE');
                if (refs.statusText) {
                    refs.statusText.textContent = state.logs.length > 0 ? 'Telemetry Live (' + state.logs.length + ')' : 'Studio Ready';
                }
            }
        } else if ((data.entry && typeof data.entry === 'object') || (typeof data.node_id === 'string' && typeof data.message === 'string')) {
            var entry = (data.entry && typeof data.entry === 'object') ? data.entry : data;
            if (typeof entry.seq === 'number' && entry.seq > state.lastSeq) {
                state.lastSeq = entry.seq;
            }
            var dup = state.logs.some(function (x) { return x.seq === entry.seq && x.node_id === entry.node_id; });
            if (!dup) {
                state.logs.push(entry);
                if (state.logs.length > MAX_UI_LOGS) {
                    state.logs = state.logs.slice(-MAX_UI_LOGS);
                }
            }
            var nid = entry.node_id || 'studio';
            if (!state.nodes[nid]) {
                state.nodes[nid] = { node_id: nid, logs: [] };
            }
            state.nodes[nid].state = entry.state || 'RUNNING';
            state.nodes[nid].progress_pct = entry.progress_pct;
            state.nodes[nid].logs = state.nodes[nid].logs || [];
            state.nodes[nid].logs.push(entry);
            setDotState(entry.state);
            if (refs.statusText) {
                refs.statusText.textContent = nid + ' · ' + (entry.state || 'OK');
            }
            if (typeof window !== 'undefined' && typeof CustomEvent === 'function') {
                window.dispatchEvent(new CustomEvent('ams:telemetry', { detail: entry }));
            }
        }
        refreshNodeFilterOptions();
        renderLogsList();
        updateProgressWatchers();
    }

    function pollNodeLogsOnce() {
        return apiFetch('/api/studio/node_logs?since_seq=' + encodeURIComponent(String(state.lastSeq)))
            .then(function (r) { return r.ok ? r.json() : null; })
            .then(function (data) {
                if (data) ingestSnapshotPayload(data);
            })
            .catch(function () { /* Keep UI silent offline */ });
    }

    function startPollingFallback() {
        if (state.pollTimer) return;
        state.pollTimer = setInterval(pollNodeLogsOnce, 2500);
    }

    function connectTelemetryStream() {
        pollNodeLogsOnce();
        if (typeof EventSource === 'undefined') {
            startPollingFallback();
            return;
        }
        try {
            var es = new EventSource('/api/studio/stream/logs');
            state.eventSource = es;
            es.addEventListener('snapshot', function (ev) {
                try { ingestSnapshotPayload(JSON.parse(ev.data)); } catch (e) {}
            });
            es.addEventListener('telemetry', function (ev) {
                try { ingestSnapshotPayload(JSON.parse(ev.data)); } catch (e) {}
            });
            es.onmessage = function (ev) {
                try { ingestSnapshotPayload(JSON.parse(ev.data)); } catch (e) {}
            };
            es.onerror = function () {
                try { es.close(); } catch (e) {}
                state.eventSource = null;
                startPollingFallback();
            };
        } catch (err) {
            startPollingFallback();
        }
    }

    function hydrateHealthCatalog() {
        return apiFetch('/api/studio/health')
            .then(function (r) { return r.ok ? r.json() : null; })
            .then(function (data) {
                if (!data || !data.models) return;
                state.healthData = data;
                var m = data.models;
                var skuLlm = document.getElementById('sku-llm-model');
                var skuImg = document.getElementById('sku-image-model');
                var skuVid = document.getElementById('sku-video-model');
                var skuAud = document.getElementById('sku-audio-model');
                if (skuLlm && m.agent) skuLlm.textContent = m.agent;
                if (skuImg && m.image) skuImg.textContent = m.image;
                if (skuVid && m.video) skuVid.textContent = m.video;
                if (skuAud && m.tts) skuAud.textContent = m.tts + (m.music ? ' + ' + m.music : '');

                if (refs.profileSelect && Array.isArray(data.compute_profiles)) {
                    clearChildren(refs.profileSelect);
                    data.compute_profiles.forEach(function (prof) {
                        var o = el('option', null, prof.replace(/_/g, ' '));
                        o.value = prof;
                        refs.profileSelect.appendChild(o);
                    });
                    if (data.compute_profiles.indexOf(state.profile) >= 0) {
                        refs.profileSelect.value = state.profile;
                    }
                }
                renderCatalogDetails(data);
            })
            .catch(function () {});
    }

    function renderCatalogDetails(data) {
        var box = refs.catalogBox;
        if (!box) return;
        clearChildren(box);
        if (!data || !data.models) {
            box.appendChild(el('div', 'ams-log-entry', 'Health catalog unavailable.'));
            return;
        }
        var rows = [
            ['SDK (GenAI / ADK)', (data.google_genai_version || '-') + ' / ' + (data.google_adk_version || '-')],
            ['Vertex Location', data.location || 'global'],
            ['Primary Copy / Agent', data.models.agent || '-'],
            ['Strategy / VLM Critic', data.models.strategy_critic || '-'],
            ['Image Engine', data.models.image || '-'],
            ['Video Engine', data.models.video || '-'],
            ['Speech / Music', (data.models.tts || '-') + ' / ' + (data.models.music || '-')],
            ['Embedding Vault', data.models.embedding || '-']
        ];
        rows.forEach(function (pair) {
            var r = el('div', 'ams-catalog-row');
            r.appendChild(el('span', 'ams-catalog-key', pair[0]));
            r.appendChild(el('span', 'ams-catalog-val', pair[1]));
            box.appendChild(r);
        });
    }

    function refreshRunsList() {
        return apiFetch('/api/studio/runs')
            .then(function (r) { return r.ok ? r.json() : null; })
            .then(function (data) {
                if (!data || !Array.isArray(data.runs)) return;
                state.runs = data.runs;
                state.activeRunId = data.active_run_id || null;
                if (!refs.runSelect) return;
                clearChildren(refs.runSelect);
                var placeholder = el('option', null, data.runs.length ? 'Select Saved Run...' : 'Unsaved Session');
                placeholder.value = '';
                refs.runSelect.appendChild(placeholder);
                data.runs.forEach(function (run) {
                    var label = (run.title || run.run_id) + ' (' + (run.node_count || 0) + ' nodes)';
                    var opt = el('option', null, label);
                    opt.value = run.run_id;
                    refs.runSelect.appendChild(opt);
                });
                if (state.activeRunId) {
                    refs.runSelect.value = state.activeRunId;
                }
            })
            .catch(function () {});
    }

    function saveRunSnapshot(createNew) {
        var snap = typeof window.getAmsCanvasState === 'function' ? window.getAmsCanvasState() : {};
        var payload = {
            run_id: createNew ? '' : (state.activeRunId || ''),
            title: snap.title || ('Campaign Run ' + new Date().toLocaleTimeString()),
            project_id: snap.project_id || 'proj_wp_speed',
            compute_profile: window.AMS_COMPUTE_PROFILE || 'Balanced_Production',
            active_stage: snap.active_stage || 3,
            canvas_nodes: snap.canvas_nodes || [],
            canvas_wires: snap.canvas_wires || [],
            models_used: (state.healthData && state.healthData.models) || {}
        };
        return apiFetch('/api/studio/runs/save', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
        })
            .then(function (r) { return r.ok ? r.json() : null; })
            .then(function (data) {
                if (data && data.active_run_id) {
                    state.activeRunId = data.active_run_id;
                    if (refs.statusText) {
                        refs.statusText.textContent = 'Saved Run ' + data.active_run_id;
                    }
                    return refreshRunsList();
                }
            })
            .catch(function () {});
    }

    function selectRunById(runId) {
        if (!runId) return;
        return apiFetch('/api/studio/runs/select', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ run_id: runId })
        })
            .then(function (r) { return r.ok ? r.json() : null; })
            .then(function (data) {
                if (data && data.manifest) {
                    state.activeRunId = data.active_run_id || runId;
                    if (typeof window.restoreAmsCanvasState === 'function') {
                        window.restoreAmsCanvasState(data.manifest);
                    }
                    if (data.manifest.compute_profile) {
                        state.profile = data.manifest.compute_profile;
                        window.AMS_COMPUTE_PROFILE = state.profile;
                        if (refs.profileSelect) refs.profileSelect.value = state.profile;
                    }
                    if (refs.statusText) {
                        refs.statusText.textContent = 'Loaded ' + (data.manifest.title || runId);
                    }
                }
            })
            .catch(function () {});
    }

    function runVaultSemanticSearch() {
        var q = refs.vaultInput ? refs.vaultInput.value.trim() : '';
        var box = refs.vaultResults;
        if (!box) return;
        clearChildren(box);
        if (!q) {
            box.appendChild(el('div', 'ams-log-entry', 'Enter a semantic query (e.g. "speed dashboard NVMe" or "container isolation").'));
            return;
        }
        box.appendChild(el('div', 'ams-log-entry', 'Searching Gemini Embedding 2 Brand Vault...'));
        apiFetch('/api/studio/vault/semantic_search', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ query: q, top_k: 6, similarity_threshold: 0.15 })
        })
            .then(function (r) { return r.ok ? r.json() : null; })
            .then(function (data) {
                clearChildren(box);
                var results = (data && (Array.isArray(data.hits) ? data.hits : (Array.isArray(data.results) ? data.results : []))) || [];
                if (results.length === 0) {
                    box.appendChild(el('div', 'ams-log-entry', 'No vault assets matched "' + q + '".'));
                    return;
                }
                results.forEach(function (item) {
                    var row = el('div', 'ams-vault-row');
                    var info = el('div');
                    var itemId = item.id || item.asset_id || '';
                    var title = el('div', 'ams-vault-title', item.title || itemId || 'Brand Asset');
                    var simVal = typeof item.similarity_score === 'number' ? item.similarity_score : item.similarity;
                    var scorePct = typeof simVal === 'number' ? Math.round(simVal * 100) + '%' : '-';
                    var sub = el('div', 'ams-vault-sub', 'Score ' + scorePct + ' · ' + (item.asset_type || 'image') + ' · ' + (item.category || 'vault'));
                    info.appendChild(title);
                    info.appendChild(sub);
                    row.appendChild(info);

                    var addBtn = el('button', 'ams-dock-btn', '+ Canvas');
                    addBtn.type = 'button';
                    addBtn.addEventListener('click', function () {
                        if (typeof window.spawnAssetOnWorkbench === 'function' && item.url) {
                            window.spawnAssetOnWorkbench(
                                itemId || ('vault_' + Date.now()),
                                item.asset_type || 'image',
                                item.url,
                                item.title || 'Brand Asset',
                                item.duration || '',
                                ''
                            );
                        }
                    });
                    row.appendChild(addBtn);
                    box.appendChild(row);
                });
            })
            .catch(function () {
                clearChildren(box);
                box.appendChild(el('div', 'ams-log-entry', 'Brand Vault search request failed.'));
            });
    }

    function setActiveTab(tabKey) {
        state.activeTab = tabKey;
        Object.keys(refs.tabButtons).forEach(function (k) {
            refs.tabButtons[k].classList.toggle('is-active', k === tabKey);
        });
        Object.keys(refs.tabPanels).forEach(function (k) {
            refs.tabPanels[k].classList.toggle('is-active', k === tabKey);
        });
    }

    function toggleDrawer(forceState) {
        state.drawerOpen = typeof forceState === 'boolean' ? forceState : !state.drawerOpen;
        if (refs.drawer) {
            refs.drawer.classList.toggle('is-open', state.drawerOpen);
        }
        if (refs.toggleBtn) {
            refs.toggleBtn.setAttribute('aria-expanded', state.drawerOpen ? 'true' : 'false');
        }
    }

    function isCopilotOpen() {
        var panel = document.getElementById('copilot-sidebar-panel');
        if (!panel) return false;
        var st = window.getComputedStyle(panel);
        if (st.display === 'none' || st.visibility === 'hidden') return false;
        var rect = panel.getBoundingClientRect();
        return rect.width > 20 && rect.height > 20;
    }

    function isInspectorOpen() {
        var insp = document.getElementById('studio-creative-inspector');
        if (!insp) return false;
        var st = window.getComputedStyle(insp);
        if (st.display === 'none' || st.visibility === 'hidden') return false;
        if (insp.classList.contains('inspector-open')) return true;
        var rightVal = parseFloat(st.right);
        return !isNaN(rightVal) && rightVal >= -10;
    }

    function syncDockPosition() {
        var inspOpen = isInspectorOpen();
        var copilotOpen = isCopilotOpen();
        var useLeft = inspOpen && !copilotOpen;
        var useShifted = inspOpen && copilotOpen;
        [refs.dock, refs.drawer].forEach(function (node) {
            if (!node) return;
            node.classList.toggle('ams-dock-left', useLeft);
            node.classList.toggle('ams-dock-shifted', useShifted);
        });
    }

    function observeDockCollisions() {
        if (typeof MutationObserver !== 'undefined') {
            var observer = new MutationObserver(syncDockPosition);
            ['studio-creative-inspector', 'copilot-sidebar-panel'].forEach(function (id) {
                var target = document.getElementById(id);
                if (target) {
                    observer.observe(target, { attributes: true, attributeFilter: ['class', 'style'] });
                }
            });
        }
        window.addEventListener('resize', syncDockPosition);
        document.addEventListener('click', function () {
            if (typeof window.requestAnimationFrame === 'function') {
                window.requestAnimationFrame(syncDockPosition);
            }
            setTimeout(syncDockPosition, 0);
        });
    }

    function mountDockUi() {
        if (document.getElementById('ams-bottom-dock')) return;

        var dock = el('div');
        dock.id = 'ams-bottom-dock';
        dock.setAttribute('role', 'region');
        dock.setAttribute('aria-label', 'Live Compute Telemetry and Run Switcher');
        refs.dock = dock;

        var dot = el('span', 'ams-status-dot');
        refs.dot = dot;
        dock.appendChild(dot);

        var status = el('span', 'ams-dock-status', 'Studio Ready');
        status.id = 'ams-dock-status';
        refs.statusText = status;
        dock.appendChild(status);

        var runHost = el('div', 'ams-select-host');
        var runSel = el('select', 'ams-dock-select');
        runSel.id = 'ams-run-select';
        runSel.setAttribute('aria-label', 'Saved Campaign Runs');
        runSel.addEventListener('change', function () {
            if (runSel.value) selectRunById(runSel.value);
        });
        refs.runSelect = runSel;
        runHost.appendChild(runSel);
        dock.appendChild(runHost);

        var saveBtn = el('button', 'ams-dock-btn', 'Save Run');
        saveBtn.type = 'button';
        saveBtn.id = 'ams-save-run-btn';
        saveBtn.addEventListener('click', function () { saveRunSnapshot(false); });
        dock.appendChild(saveBtn);

        var profHost = el('div', 'ams-select-host');
        var profSel = el('select', 'ams-dock-select');
        profSel.id = 'ams-compute-profile';
        profSel.setAttribute('aria-label', 'Compute Profile');
        ['Live_Demo_Fast', 'Balanced_Production', 'Hero_Campaign'].forEach(function (p) {
            var o = el('option', null, p.replace(/_/g, ' '));
            o.value = p;
            profSel.appendChild(o);
        });
        profSel.value = state.profile;
        profSel.addEventListener('change', function () {
            state.profile = profSel.value;
            window.AMS_COMPUTE_PROFILE = state.profile;
            if (window.localStorage) {
                try { window.localStorage.setItem('ams_compute_profile', state.profile); } catch (e) {}
            }
        });
        refs.profileSelect = profSel;
        profHost.appendChild(profSel);
        dock.appendChild(profHost);

        var toggleBtn = el('button', 'ams-dock-btn', 'Logs & Vault');
        toggleBtn.type = 'button';
        toggleBtn.id = 'ams-dock-toggle-btn';
        toggleBtn.setAttribute('aria-expanded', 'false');
        toggleBtn.addEventListener('click', function () { toggleDrawer(); });
        refs.toggleBtn = toggleBtn;
        dock.appendChild(toggleBtn);

        // Collapsible Command Drawer
        var drawer = el('div');
        drawer.id = 'ams-dock-drawer';
        refs.drawer = drawer;

        var hdr = el('div', 'ams-drawer-header');
        var tabsRow = el('div', 'ams-drawer-tabs');
        refs.tabButtons = {};
        [
            ['logs', 'Compute Logs'],
            ['vault', 'Brand Vault'],
            ['models', 'Models & Runs']
        ].forEach(function (pair) {
            var b = el('button', 'ams-dock-btn ams-tab-btn', pair[1]);
            b.type = 'button';
            if (pair[0] === 'logs') b.classList.add('is-active');
            b.addEventListener('click', function () { setActiveTab(pair[0]); });
            refs.tabButtons[pair[0]] = b;
            tabsRow.appendChild(b);
        });
        hdr.appendChild(tabsRow);

        var presBtn = el('button', 'ams-dock-btn', 'Team Presenter');
        presBtn.type = 'button';
        presBtn.id = 'ams-open-presenter-btn';
        presBtn.addEventListener('click', function () {
            toggleDrawer(false);
            if (typeof window.openPresenterStudioModal === 'function') {
                window.openPresenterStudioModal();
            }
        });
        hdr.appendChild(presBtn);

        var closeBtn = el('button', 'ams-dock-btn', 'Close');
        closeBtn.type = 'button';
        closeBtn.addEventListener('click', function () { toggleDrawer(false); });
        hdr.appendChild(closeBtn);
        drawer.appendChild(hdr);

        refs.tabPanels = {};

        // Panel 1: Compute Logs
        var logsPanel = el('div', 'ams-panel is-active');
        var logsToolbar = el('div', 'ams-toolbar-row');
        var filterHost = el('div', 'ams-select-host');
        var nodeFilter = el('select', 'ams-dock-select');
        nodeFilter.id = 'ams-log-node-filter';
        var optAll = el('option', null, 'All Nodes');
        optAll.value = 'ALL';
        nodeFilter.appendChild(optAll);
        nodeFilter.addEventListener('change', renderLogsList);
        refs.nodeFilter = nodeFilter;
        filterHost.appendChild(nodeFilter);
        logsToolbar.appendChild(filterHost);

        var clearBtn = el('button', 'ams-dock-btn', 'Clear Logs');
        clearBtn.type = 'button';
        clearBtn.addEventListener('click', function () {
            apiFetch('/api/studio/node_logs/clear', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({})
            }).then(function () {
                state.logs = [];
                renderLogsList();
            }).catch(function () {});
        });
        logsToolbar.appendChild(clearBtn);
        logsPanel.appendChild(logsToolbar);

        var logsBox = el('div', 'ams-scroll-body');
        logsBox.id = 'ams-telemetry-logs-list';
        refs.logsList = logsBox;
        logsPanel.appendChild(logsBox);
        refs.tabPanels.logs = logsPanel;
        drawer.appendChild(logsPanel);

        // Panel 2: Semantic Brand Vault Search
        var vaultPanel = el('div', 'ams-panel');
        var searchRow = el('div', 'ams-search-row');
        var inputHost = el('div', 'ams-select-host');
        var vInput = el('input', 'ams-dock-input');
        vInput.type = 'text';
        vInput.id = 'ams-vault-search-input';
        vInput.placeholder = 'Semantic Brand Vault query (Gemini Embedding 2)...';
        vInput.addEventListener('keydown', function (ev) {
            if (ev.key === 'Enter') runVaultSemanticSearch();
        });
        refs.vaultInput = vInput;
        inputHost.appendChild(vInput);
        searchRow.appendChild(inputHost);

        var searchBtn = el('button', 'ams-dock-btn-accent', 'Search');
        searchBtn.type = 'button';
        searchBtn.id = 'ams-vault-search-btn';
        searchBtn.addEventListener('click', runVaultSemanticSearch);
        searchRow.appendChild(searchBtn);

        var reindexBtn = el('button', 'ams-dock-btn ams-dock-btn-lg', 'Reindex');
        reindexBtn.type = 'button';
        reindexBtn.addEventListener('click', function () {
            apiFetch('/api/studio/vault/reindex', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' })
                .then(function (r) { return r.json(); })
                .then(function (d) {
                    clearChildren(refs.vaultResults);
                    var indexedCount = (d && (d.count !== undefined ? d.count : d.total_indexed)) || 0;
                    refs.vaultResults.appendChild(el('div', 'ams-log-entry', 'Vault reindexed: ' + indexedCount + ' assets.'));
                }).catch(function () {});
        });
        searchRow.appendChild(reindexBtn);
        vaultPanel.appendChild(searchRow);

        var vaultResults = el('div', 'ams-scroll-body');
        vaultResults.id = 'ams-vault-results';
        vaultResults.appendChild(el('div', 'ams-log-entry', 'Search CloudHost visual keyframes, logos, and videos semantically.'));
        refs.vaultResults = vaultResults;
        vaultPanel.appendChild(vaultResults);
        refs.tabPanels.vault = vaultPanel;
        drawer.appendChild(vaultPanel);

        // Panel 3: Active Model Catalog & Runs
        var modelsPanel = el('div', 'ams-panel');
        var modelsToolbar = el('div', 'ams-toolbar-row');
        modelsToolbar.appendChild(el('span', 'ams-dock-label', 'Live Routed Model Catalog'));
        var newRunBtn = el('button', 'ams-dock-btn', '+ New Run Snapshot');
        newRunBtn.type = 'button';
        newRunBtn.addEventListener('click', function () { saveRunSnapshot(true); });
        modelsToolbar.appendChild(newRunBtn);
        modelsPanel.appendChild(modelsToolbar);

        var catalogBox = el('div', 'ams-scroll-body');
        refs.catalogBox = catalogBox;
        modelsPanel.appendChild(catalogBox);
        refs.tabPanels.models = modelsPanel;
        drawer.appendChild(modelsPanel);

        document.body.appendChild(dock);
        document.body.appendChild(drawer);
    }

    function boot() {
        mountDockUi();
        syncDockPosition();
        observeDockCollisions();
        renderLogsList();
        hydrateHealthCatalog();
        refreshRunsList();
        connectTelemetryStream();
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', boot);
    } else {
        boot();
    }
})();
