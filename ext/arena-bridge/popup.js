document.addEventListener('DOMContentLoaded', () => {
    const modeLoopBtn = document.getElementById('modeLoopBtn');
    const modeGroupBtn = document.getElementById('modeGroupBtn');
    const panelLoop = document.getElementById('panelLoop');
    const panelGroup = document.getElementById('panelGroup');
    const statusBanner = document.getElementById('statusBanner');

    // Режим 1: Цикл 2 вкладок
    const tabASelect = document.getElementById('tabASelect');
    const tabBSelect = document.getElementById('tabBSelect');
    const setTabABtn = document.getElementById('setTabABtn');
    const setTabBBtn = document.getElementById('setTabBBtn');
    const pairPromptInput = document.getElementById('pairPromptInput');
    const createPairBtn = document.getElementById('createPairBtn');
    const pairsList = document.getElementById('pairsList');

    // Режим 2: Групповая почта
    const groupNameInput = document.getElementById('groupNameInput');
    const groupTabSelect = document.getElementById('groupTabSelect');
    const pickActiveTabBtn = document.getElementById('pickActiveTabBtn');
    const agentIdInput = document.getElementById('agentIdInput');
    const roleSelect = document.getElementById('roleSelect');
    const addMemberBtn = document.getElementById('addMemberBtn');
    const draftList = document.getElementById('draftList');
    const includeRosterCheckbox = document.getElementById('includeRosterCheckbox');
    const autoLinkCheckbox = document.getElementById('autoLinkCheckbox');
    const seedTargetSelect = document.getElementById('seedTargetSelect');
    const groupPromptInput = document.getElementById('groupPromptInput');
    const createGroupBtn = document.getElementById('createGroupBtn');
    const groupsList = document.getElementById('groupsList');

    let tabMap = {};
    let availableHttpTabs = [];
    let currentWindowId = null;
    let draftMembers = []; // [{ tabId, agentId, role }]
    let autoIdDirty = false;

    // Состояния инлайн-форм и несохранённого черновика между открытиями popup
    const POPUP_DRAFT_KEY = 'popupDraft';
    let manualMailState = null;    // { groupId, agentId, text }
    let groupTaskDraft = null;     // { groupId, targetMode, text }
    let addMemberDraft = null;     // { groupId, tabId, agentId, role, dirtyId }
    let replaceMemberDraft = null; // { groupId, agentId, tabId }
    let expandedGroupLogs = new Set();
    let isRestoringPopupDraft = false;
    let restoredSeedTarget = null;

    function showStatus(msg) {
        if (!msg) {
            statusBanner.style.display = 'none';
            statusBanner.textContent = '';
            return;
        }
        statusBanner.textContent = msg;
        statusBanner.style.display = 'block';
    }

    function sendBgMessage(payload) {
        return new Promise((resolve) => {
            chrome.runtime.sendMessage(payload, (response) => {
                if (chrome.runtime.lastError) {
                    resolve({ ok: false, error: chrome.runtime.lastError.message });
                } else {
                    resolve(response || { ok: true });
                }
            });
        });
    }

    async function ensureHostPermissionsForTabIds(tabIds) {
        const origins = Array.from(new Set(
            tabIds
                .map((id) => tabMap[id]?.url || tabMap[id]?.pendingUrl)
                .filter((u) => u && /^https?:\/\//i.test(u))
                .map((u) => {
                    try {
                        return `${new URL(u).origin}/*`;
                    } catch (_) {
                        return null;
                    }
                })
                .filter(Boolean)
        ));
        if (origins.length === 0) return true;
        try {
            const hasAll = await chrome.permissions.contains({ origins });
            if (hasAll) return true;
            return await chrome.permissions.request({ origins });
        } catch (_) {
            return true;
        }
    }

    function savePopupDraft() {
        if (isRestoringPopupDraft) return;

        const snapshot = {
            tabA: tabASelect.value,
            tabB: tabBSelect.value,
            pairPrompt: pairPromptInput.value,
            groupName: groupNameInput.value,
            groupTab: groupTabSelect.value,
            agentId: agentIdInput.value,
            role: roleSelect.value,
            draftMembers: draftMembers.map((m) => ({
                tabId: m.tabId,
                agentId: m.agentId,
                role: m.role
            })),
            autoIdDirty,
            includeRoster: includeRosterCheckbox.checked,
            autoLink: autoLinkCheckbox.checked,
            seedTarget: seedTargetSelect.value,
            groupPrompt: groupPromptInput.value,
            manualMailState: manualMailState ? { ...manualMailState } : null,
            groupTaskDraft: groupTaskDraft ? { ...groupTaskDraft } : null,
            addMemberDraft: addMemberDraft ? { ...addMemberDraft } : null,
            replaceMemberDraft: replaceMemberDraft ? { ...replaceMemberDraft } : null,
            expandedGroupLogs: Array.from(expandedGroupLogs)
        };

        try {
            const write = chrome.storage.local.set({ [POPUP_DRAFT_KEY]: snapshot });
            if (write && typeof write.catch === 'function') {
                write.catch((err) => console.error('[Arena Bridge Popup] Не удалось сохранить черновик:', err));
            }
        } catch (err) {
            console.error('[Arena Bridge Popup] Не удалось сохранить черновик:', err);
        }
    }

    async function restorePopupDraft() {
        isRestoringPopupDraft = true;
        try {
            const data = await chrome.storage.local.get([POPUP_DRAFT_KEY]);
            const saved = data[POPUP_DRAFT_KEY];
            if (!saved || typeof saved !== 'object') return;

            const restoreSelect = (select, value) => {
                const target = String(value ?? '');
                if (target && Array.from(select.options).some((option) => option.value === target)) {
                    select.value = target;
                }
            };

            restoreSelect(tabASelect, saved.tabA);
            restoreSelect(tabBSelect, saved.tabB);
            restoreSelect(groupTabSelect, saved.groupTab);
            pairPromptInput.value = String(saved.pairPrompt || '');
            groupNameInput.value = String(saved.groupName || '');
            groupPromptInput.value = String(saved.groupPrompt || '');
            agentIdInput.value = String(saved.agentId || '');
            roleSelect.value = saved.role === 'decider' ? 'decider' : 'executor';
            includeRosterCheckbox.checked = saved.includeRoster !== false;
            autoLinkCheckbox.checked = Boolean(saved.autoLink);
            autoIdDirty = Boolean(saved.autoIdDirty);
            restoredSeedTarget = saved.seedTarget ? String(saved.seedTarget) : null;

            draftMembers = Array.isArray(saved.draftMembers)
                ? saved.draftMembers
                    .filter((m) => m && Number.isInteger(Number(m.tabId)) && String(m.agentId || '').trim())
                    .map((m) => ({
                        tabId: Number(m.tabId),
                        agentId: String(m.agentId).trim(),
                        role: m.role === 'executor' ? 'executor' : 'decider'
                    }))
                : [];

            const mail = saved.manualMailState;
            manualMailState = mail && mail.groupId && mail.agentId
                ? { groupId: String(mail.groupId), agentId: String(mail.agentId), text: String(mail.text || '') }
                : null;

            const gTask = saved.groupTaskDraft;
            groupTaskDraft = gTask && gTask.groupId
                ? {
                    groupId: String(gTask.groupId),
                    targetMode: String(gTask.targetMode || '__first_decider__'),
                    text: String(gTask.text || '')
                }
                : null;

            const add = saved.addMemberDraft;
            addMemberDraft = add && add.groupId
                ? {
                    groupId: String(add.groupId),
                    tabId: Number.isInteger(Number(add.tabId)) ? Number(add.tabId) : null,
                    agentId: String(add.agentId || ''),
                    role: add.role === 'decider' ? 'decider' : 'executor',
                    dirtyId: Boolean(add.dirtyId)
                }
                : null;

            const rep = saved.replaceMemberDraft;
            replaceMemberDraft = rep && rep.groupId && rep.agentId
                ? {
                    groupId: String(rep.groupId),
                    agentId: String(rep.agentId),
                    tabId: Number.isInteger(Number(rep.tabId)) ? Number(rep.tabId) : null
                }
                : null;

            expandedGroupLogs = new Set(
                Array.isArray(saved.expandedGroupLogs) ? saved.expandedGroupLogs.map(String) : []
            );
        } catch (err) {
            console.error('[Arena Bridge Popup] Не удалось восстановить черновик:', err);
        } finally {
            isRestoringPopupDraft = false;
        }
    }

    function setActivePopupMode(mode, persist = true) {
        showStatus('');
        const isGroup = mode === 'group';
        modeLoopBtn.classList.toggle('active', !isGroup);
        modeGroupBtn.classList.toggle('active', isGroup);
        panelLoop.classList.toggle('active', !isGroup);
        panelGroup.classList.toggle('active', isGroup);
        if (persist) {
            chrome.storage.local.set({ popupMode: isGroup ? 'group' : 'loop' });
        }
    }

    modeLoopBtn.addEventListener('click', () => setActivePopupMode('loop'));
    modeGroupBtn.addEventListener('click', () => setActivePopupMode('group'));

    function formatTabLabel(tab) {
        const isCurrentWinActive = tab.active && tab.windowId === currentWindowId;
        const activeMark = isCurrentWinActive ? '★ ' : '';
        const discardedMark = tab.discarded ? '[СПИТ] ' : '';
        const winMark = tab.windowId !== currentWindowId ? `[Окно ${tab.windowId}] ` : '';
        const tabIdStr = `[#${tab.id}]`;

        const effectiveUrl = tab.url || tab.pendingUrl || '';
        let typeMark = '';
        let pathStr = '';
        if (effectiveUrl) {
            try {
                const u = new URL(effectiveUrl);
                if (u.pathname.startsWith('/agent')) typeMark = '[Agent] ';
                else if (u.pathname.startsWith('/c/')) typeMark = '[Chat] ';
                pathStr = u.hostname + u.pathname;
                if (pathStr.length > 28) {
                    pathStr = pathStr.substring(0, 15) + '...' + pathStr.substring(pathStr.length - 10);
                }
            } catch (_) {
                pathStr = effectiveUrl.substring(0, 20);
            }
        }
        const titleStr = (tab.title || 'Без названия').substring(0, 22);
        return `${activeMark}${discardedMark}${typeMark}${winMark}${tabIdStr} ${titleStr} (${pathStr})`;
    }

    async function loadTabs() {
        const currentWin = await chrome.windows.getCurrent();
        currentWindowId = currentWin?.id ?? null;

        const allTabs = await chrome.tabs.query({});
        const httpTabs = (allTabs || []).filter((t) => {
            const url = t.url || t.pendingUrl || '';
            return /^https?:\/\//i.test(url);
        });
        availableHttpTabs = httpTabs;

        httpTabs.sort((a, b) => {
            const aCur = a.windowId === currentWindowId ? 0 : 1;
            const bCur = b.windowId === currentWindowId ? 0 : 1;
            if (aCur !== bCur) return aCur - bCur;
            const aUrl = a.url || a.pendingUrl || '';
            const bUrl = b.url || b.pendingUrl || '';
            const aArena = aUrl.includes('arena.ai') ? 0 : 1;
            const bArena = bUrl.includes('arena.ai') ? 0 : 1;
            if (aArena !== bArena) return aArena - bArena;
            return a.index - b.index;
        });

        tabASelect.innerHTML = '';
        tabBSelect.innerHTML = '';
        groupTabSelect.innerHTML = '';
        tabMap = {};

        for (const t of allTabs || []) {
            tabMap[t.id] = t;
        }

        if (httpTabs.length === 0) {
            const opt = document.createElement('option');
            opt.text = 'Подходящие вкладки (http/https) не найдены';
            tabASelect.add(opt);
            tabBSelect.add(opt.cloneNode(true));
            groupTabSelect.add(opt.cloneNode(true));
            return;
        }

        for (const tab of httpTabs) {
            const label = formatTabLabel(tab);
            const opt = document.createElement('option');
            opt.value = String(tab.id);
            opt.text = label;
            tabASelect.add(opt);
            tabBSelect.add(opt.cloneNode(true));
            groupTabSelect.add(opt.cloneNode(true));
        }

        const activeTab = httpTabs.find((t) => t.active && t.windowId === currentWindowId) || httpTabs[0];
        if (activeTab) {
            tabASelect.value = String(activeTab.id);
            groupTabSelect.value = String(activeTab.id);
            const otherTab = httpTabs.find((t) => t.id !== activeTab.id);
            if (otherTab) {
                tabBSelect.value = String(otherTab.id);
            }
        }
    }

    async function focusTab(tabId) {
        try {
            const tab = await chrome.tabs.get(tabId);
            await chrome.windows.update(tab.windowId, { focused: true });
            await chrome.tabs.update(tabId, { active: true });
        } catch (_) {
            showStatus(`Вкладка #${tabId} уже закрыта.`);
        }
    }

    // =========================================================================
    // РЕЖИМ 1: ЦИКЛ 2 ВКЛАДОК
    // =========================================================================

    setTabABtn.addEventListener('click', async () => {
        const tabs = await chrome.tabs.query({ active: true, currentWindow: true });
        if (tabs?.[0]) {
            tabASelect.value = String(tabs[0].id);
            savePopupDraft();
        }
    });

    setTabBBtn.addEventListener('click', async () => {
        const tabs = await chrome.tabs.query({ active: true, currentWindow: true });
        if (tabs?.[0]) {
            tabBSelect.value = String(tabs[0].id);
            savePopupDraft();
        }
    });

    createPairBtn.addEventListener('click', async () => {
        showStatus('');
        const tabAId = parseInt(tabASelect.value, 10);
        const tabBId = parseInt(tabBSelect.value, 10);
        const initialPrompt = pairPromptInput.value.trim();

        if (Number.isNaN(tabAId) || Number.isNaN(tabBId)) {
            showStatus('Выберите корректные вкладки.');
            return;
        }
        if (tabAId === tabBId) {
            showStatus('Вкладка A и Вкладка B должны быть разными!');
            return;
        }

        const permOk = await ensureHostPermissionsForTabIds([tabAId, tabBId]);
        if (!permOk) {
            showStatus('Не выдано разрешение на доступ к сайту выбранных вкладок.');
            return;
        }

        const prevLabel = createPairBtn.textContent;
        createPairBtn.disabled = true;
        createPairBtn.textContent = 'Проверка вкладок...';
        try {
            const res = await sendBgMessage({
                action: 'CREATE_PAIR',
                tabA: tabAId,
                tabB: tabBId,
                initialPrompt
            });

            if (!res.ok) {
                showStatus(res.error || 'Не удалось создать пару.');
                return;
            }
            pairPromptInput.value = '';
            savePopupDraft();
        } finally {
            createPairBtn.disabled = false;
            createPairBtn.textContent = prevLabel;
        }
    });

    function createPairDetailLine(label, tabId) {
        const line = document.createElement('div');
        line.style.display = 'flex';
        line.style.justifyContent = 'space-between';
        line.style.alignItems = 'center';
        line.style.gap = '6px';

        const textSpan = document.createElement('span');
        textSpan.style.overflow = 'hidden';
        textSpan.style.textOverflow = 'ellipsis';
        textSpan.style.whiteSpace = 'nowrap';
        const strong = document.createElement('strong');
        strong.textContent = `${label}: `;
        textSpan.appendChild(strong);
        const val = tabMap[tabId] ? formatTabLabel(tabMap[tabId]) : `Вкладка #${tabId} (закрыта)`;
        textSpan.appendChild(document.createTextNode(val));

        const jumpBtn = document.createElement('button');
        jumpBtn.className = 'btn-small';
        jumpBtn.textContent = '↗';
        jumpBtn.title = `Переключиться на вкладку #${tabId}`;
        jumpBtn.addEventListener('click', () => focusTab(tabId));

        line.appendChild(textSpan);
        line.appendChild(jumpBtn);
        return line;
    }

    function renderPairs(pairs) {
        pairsList.innerHTML = '';
        const keys = Object.keys(pairs);

        const runningCount = keys.filter((k) => pairs[k]?.running).length;
        modeLoopBtn.textContent = runningCount > 0 ? `Цикл 2 вкладок (${runningCount})` : 'Цикл 2 вкладок';

        if (keys.length === 0) {
            const empty = document.createElement('div');
            empty.style.color = '#777';
            empty.style.fontStyle = 'italic';
            empty.textContent = 'Нет активных пар';
            pairsList.appendChild(empty);
            return;
        }

        for (const pairId of keys) {
            const pair = pairs[pairId];

            const card = document.createElement('div');
            card.className = 'pair-card';

            const header = document.createElement('div');
            header.className = 'pair-header';

            const title = document.createElement('span');
            title.textContent = `Пара #${pairId.slice(-4)} · Раунд ${pair.round || 0}`;

            const badge = document.createElement('span');
            badge.className = `badge ${pair.running ? 'running' : 'paused'}`;
            badge.textContent = pair.running ? `РАБОТАЕТ (Ждёт: ${pair.turn})` : 'ПАУЗА';

            header.appendChild(title);
            header.appendChild(badge);
            card.appendChild(header);

            const details = document.createElement('div');
            details.className = 'pair-details';
            details.appendChild(createPairDetailLine('A', pair.tabA));
            details.appendChild(createPairDetailLine('B', pair.tabB));
            card.appendChild(details);

            if (pair.lastError) {
                const errBox = document.createElement('div');
                errBox.className = 'pair-error';
                errBox.textContent = pair.lastError;
                card.appendChild(errBox);
            }

            const actions = document.createElement('div');
            actions.className = 'pair-actions';

            const toggleBtn = document.createElement('button');
            toggleBtn.className = 'toggle';
            toggleBtn.textContent = pair.running ? 'Пауза' : 'Продолжить';
            toggleBtn.addEventListener('click', async () => {
                showStatus('');
                const res = await sendBgMessage({ action: 'TOGGLE_PAIR', pairId });
                if (!res.ok) showStatus(res.error);
            });

            const triggerBtn = document.createElement('button');
            triggerBtn.className = 'secondary';
            triggerBtn.textContent = 'Забрать ответ';
            triggerBtn.title = `Принудительно забрать готовый ответ с вкладки ${pair.turn}`;
            triggerBtn.addEventListener('click', async () => {
                showStatus('');
                const res = await sendBgMessage({ action: 'TRIGGER_PAIR_MANUALLY', pairId });
                if (!res.ok) showStatus(res.error);
            });

            const deleteBtn = document.createElement('button');
            deleteBtn.className = 'danger';
            deleteBtn.textContent = 'Удалить';
            deleteBtn.addEventListener('click', async () => {
                showStatus('');
                await sendBgMessage({ action: 'REMOVE_PAIR', pairId });
            });

            actions.appendChild(toggleBtn);
            actions.appendChild(triggerBtn);
            actions.appendChild(deleteBtn);
            card.appendChild(actions);

            pairsList.appendChild(card);
        }
    }

    // =========================================================================
    // РЕЖИМ 2: ГРУППОВАЯ ПОЧТА
    // =========================================================================

    function suggestNextAgentId(role) {
        const existingIds = new Set(draftMembers.map((m) => m.agentId.toLowerCase()));
        const prefix = role === 'executor' ? 'worker' : 'decider';
        let n = 1;
        while (existingIds.has(`${prefix}${n}`)) n++;
        return `${prefix}${n}`;
    }

    function updateSuggestedId() {
        if (!autoIdDirty || !agentIdInput.value.trim()) {
            agentIdInput.value = suggestNextAgentId(roleSelect.value);
            autoIdDirty = false;
        }
    }

    agentIdInput.addEventListener('input', () => {
        autoIdDirty = agentIdInput.value.trim().length > 0;
    });

    roleSelect.addEventListener('change', () => {
        if (!autoIdDirty) {
            agentIdInput.value = suggestNextAgentId(roleSelect.value);
        }
    });

    pickActiveTabBtn.addEventListener('click', async () => {
        const tabs = await chrome.tabs.query({ active: true, currentWindow: true });
        if (tabs?.[0]) {
            groupTabSelect.value = String(tabs[0].id);
            savePopupDraft();
        }
    });

    function renderDraftMembers() {
        draftList.innerHTML = '';
        seedTargetSelect.innerHTML = '';

        if (draftMembers.length === 0) {
            const empty = document.createElement('div');
            empty.style.color = '#777';
            empty.style.fontStyle = 'italic';
            empty.style.fontSize = '11px';
            empty.textContent = 'Добавьте минимум 2 вкладки (принимающих решения и исполнителей)...';
            draftList.appendChild(empty);

            const opt = document.createElement('option');
            opt.value = '';
            opt.text = '(участники не добавлены)';
            seedTargetSelect.add(opt);
            return;
        }

        const decidersOpt = document.createElement('option');
        decidersOpt.value = '__all_deciders__';
        decidersOpt.text = 'Все принимающие решения';
        seedTargetSelect.add(decidersOpt);

        for (let i = 0; i < draftMembers.length; i++) {
            const m = draftMembers[i];

            const item = document.createElement('div');
            item.className = 'draft-item';

            const info = document.createElement('div');
            info.className = 'draft-item-info';

            const roleBadge = document.createElement('span');
            roleBadge.className = `role-badge role-${m.role}`;
            roleBadge.textContent = m.role === 'decider' ? 'РЕШЕНИЯ' : 'ИСПОЛН.';

            const idSpan = document.createElement('strong');
            idSpan.textContent = m.agentId;

            const isTabAlive = Boolean(tabMap[m.tabId]);
            const tabSpan = document.createElement('span');
            tabSpan.className = `draft-item-tab${isTabAlive ? '' : ' closed'}`;
            tabSpan.textContent = isTabAlive ? formatTabLabel(tabMap[m.tabId]) : `Вкладка #${m.tabId} (закрыта!)`;

            info.appendChild(roleBadge);
            info.appendChild(idSpan);
            info.appendChild(tabSpan);

            const rmBtn = document.createElement('button');
            rmBtn.className = 'btn-small';
            rmBtn.style.color = '#ff8a80';
            rmBtn.textContent = '×';
            rmBtn.addEventListener('click', () => {
                draftMembers.splice(i, 1);
                renderDraftMembers();
                updateSuggestedId();
                savePopupDraft();
            });

            item.appendChild(info);
            item.appendChild(rmBtn);
            draftList.appendChild(item);

            const targetOpt = document.createElement('option');
            targetOpt.value = m.agentId;
            targetOpt.text = `${m.agentId} (${m.role === 'decider' ? 'решения' : 'исполнитель'})`;
            seedTargetSelect.add(targetOpt);
        }

        const firstDecider = draftMembers.find((m) => m.role === 'decider');
        seedTargetSelect.value = firstDecider ? firstDecider.agentId : draftMembers[0].agentId;
        if (restoredSeedTarget !== null) {
            const requestedTarget = restoredSeedTarget;
            restoredSeedTarget = null;
            if (Array.from(seedTargetSelect.options).some((option) => option.value === requestedTarget)) {
                seedTargetSelect.value = requestedTarget;
            }
        }
    }

    addMemberBtn.addEventListener('click', () => {
        showStatus('');
        const tabId = parseInt(groupTabSelect.value, 10);
        const agentId = agentIdInput.value.trim();
        const role = roleSelect.value;

        if (Number.isNaN(tabId)) {
            showStatus('Выберите корректную вкладку.');
            return;
        }
        if (!agentId || !/^[a-zA-Z0-9_-]+$/.test(agentId)) {
            showStatus('Позывной может содержать только латинские буквы, цифры, "_" или "-".');
            return;
        }
        if (['all', 'все', 'deciders', 'decider', 'executors', 'executor', 'workers', 'user', 'system'].includes(agentId.toLowerCase())) {
            showStatus(`Позывной "${agentId}" зарезервирован системой.`);
            return;
        }
        if (draftMembers.some((m) => m.agentId.toLowerCase() === agentId.toLowerCase())) {
            showStatus(`Позывной "${agentId}" уже есть в черновике.`);
            return;
        }
        if (draftMembers.some((m) => m.tabId === tabId)) {
            showStatus(`Вкладка #${tabId} уже добавлена в эту группу.`);
            return;
        }

        draftMembers.push({ tabId, agentId, role });
        autoIdDirty = false;
        renderDraftMembers();
        updateSuggestedId();

        const usedTabs = new Set(draftMembers.map((m) => m.tabId));
        const nextOpt = Array.from(groupTabSelect.options).find((o) => !usedTabs.has(parseInt(o.value, 10)));
        if (nextOpt) groupTabSelect.value = nextOpt.value;
        savePopupDraft();
    });

    createGroupBtn.addEventListener('click', async () => {
        showStatus('');
        if (draftMembers.length < 2) {
            showStatus('Добавьте минимум 2 вкладки для создания группы.');
            return;
        }

        const permOk = await ensureHostPermissionsForTabIds(draftMembers.map((m) => m.tabId));
        if (!permOk) {
            showStatus('Не выдано разрешение на доступ к сайту выбранных вкладок.');
            return;
        }

        const prevLabel = createGroupBtn.textContent;
        createGroupBtn.disabled = true;
        createGroupBtn.textContent = 'Проверка вкладок...';
        try {
            const res = await sendBgMessage({
                action: 'CREATE_GROUP',
                name: groupNameInput.value.trim(),
                members: draftMembers,
                initialTarget: seedTargetSelect.value,
                initialPrompt: groupPromptInput.value.trim(),
                includeRoster: includeRosterCheckbox.checked,
                autoLink: autoLinkCheckbox.checked
            });

            if (!res.ok) {
                showStatus(res.error || 'Не удалось создать группу.');
                return;
            }

            draftMembers = [];
            groupNameInput.value = '';
            groupPromptInput.value = '';
            autoIdDirty = false;
            renderDraftMembers();
            updateSuggestedId();
            savePopupDraft();
        } finally {
            createGroupBtn.disabled = false;
            createGroupBtn.textContent = prevLabel;
        }
    });

    function buildGroupPromptText(group) {
        const lines = group.members.map(
            (m) => `- ${m.agentId} (роль: ${m.role} / ${m.role === 'decider' ? 'решения — анализ, критика, делегирование' : 'исполнитель — «руки», выполнение и отчёт'})`
        );
        return [
            `Группа "${group.name}". Состав команды:`,
            ...lines,
            '',
            'Правила:',
            '- Принимающие (decider) обсуждают/критикуют планы между собой и ставят задачи исполнителям (executor).',
            '- Исполнители выполняют поручения и отчитываются обратно.',
            '- Для отправки письма вставьте в ответ блок:',
            '[MAIL to="ID_получателя"]',
            'Текст письма...',
            '[/MAIL]',
            'Можно указывать несколько ID через запятую или to="deciders" / to="executors" / to="all".',
            'Если ждёте ответов — ставьте [WAIT], если всё полностью готово — [DONE].'
        ].join('\n');
    }

    function suggestGroupMemberId(group, role) {
        const existingIds = new Set((group.members || []).map((m) => m.agentId.toLowerCase()));
        const prefix = role === 'executor' ? 'worker' : 'decider';
        let n = 1;
        while (existingIds.has(`${prefix}${n}`)) n++;
        return `${prefix}${n}`;
    }

    function renderGroups(groups) {
        const prevActiveEl = document.activeElement;
        const wasTypingInlineMail = prevActiveEl?.dataset?.inlineMailInput === '1';
        const wasTypingAddId = prevActiveEl?.dataset?.inlineAddId === '1';
        const wasTypingGroupTask = prevActiveEl?.dataset?.inlineGroupTask === '1';

        groupsList.innerHTML = '';
        const keys = Object.keys(groups);

        const runningCount = keys.filter((k) => groups[k]?.running).length;
        modeGroupBtn.textContent = runningCount > 0 ? `Групповая почта (${runningCount})` : 'Групповая почта';

        if (keys.length === 0) {
            const empty = document.createElement('div');
            empty.style.color = '#777';
            empty.style.fontStyle = 'italic';
            empty.textContent = 'Нет активных групп';
            groupsList.appendChild(empty);
            return;
        }

        let inputToRefocus = null;

        for (const groupId of keys) {
            const group = groups[groupId];

            const card = document.createElement('div');
            card.className = 'group-card';

            const header = document.createElement('div');
            header.className = 'group-header';

            const title = document.createElement('span');
            title.textContent = `${group.name} · Раунд ${group.round || 0}`;

            const badge = document.createElement('span');
            badge.className = `badge ${group.running ? 'running' : 'paused'}`;
            badge.textContent = group.running ? 'РАБОТАЕТ' : 'ПАУЗА';

            header.appendChild(title);
            header.appendChild(badge);
            card.appendChild(header);

            for (const m of group.members || []) {
                const row = document.createElement('div');
                row.className = 'member-row';

                const rowTop = document.createElement('div');
                rowTop.className = 'member-row-top';

                const main = document.createElement('div');
                main.className = 'member-main';

                const top = document.createElement('div');
                top.className = 'member-top';

                const roleBadge = document.createElement('span');
                roleBadge.className = `role-badge role-${m.role}`;
                roleBadge.textContent = m.role === 'decider' ? 'РЕШЕНИЯ' : 'ИСПОЛН.';

                const idEl = document.createElement('strong');
                idEl.textContent = m.agentId;

                const statePill = document.createElement('span');
                const statusVal = m.status || 'idle';
                statePill.className = `state-pill state-${statusVal}`;
                if (statusVal === 'busy') statePill.textContent = 'ДУМАЕТ...';
                else if (statusVal === 'sending') statePill.textContent = 'ОТПРАВКА...';
                else if (statusVal === 'error') statePill.textContent = 'ОШИБКА';
                else statePill.textContent = 'ОЖИДАЕТ';

                top.appendChild(roleBadge);
                top.appendChild(idEl);
                top.appendChild(statePill);

                if (m.inbox && m.inbox.length > 0) {
                    const qPill = document.createElement('span');
                    qPill.className = 'queue-pill';
                    qPill.textContent = `ОЧЕРЕДЬ: ${m.inbox.length}`;
                    top.appendChild(qPill);
                }

                const sub = document.createElement('div');
                sub.className = 'member-sub';
                sub.textContent = tabMap[m.tabId] ? formatTabLabel(tabMap[m.tabId]) : `Вкладка #${m.tabId} (закрыта)`;

                main.appendChild(top);
                main.appendChild(sub);

                if (m.lastError) {
                    const errEl = document.createElement('div');
                    errEl.className = 'member-err';
                    errEl.textContent = m.lastError;
                    main.appendChild(errEl);
                }

                const btns = document.createElement('div');
                btns.className = 'member-btns';

                const focusBtn = document.createElement('button');
                focusBtn.className = 'secondary';
                focusBtn.textContent = '↗';
                focusBtn.title = `Перейти на вкладку #${m.tabId}`;
                focusBtn.addEventListener('click', () => focusTab(m.tabId));

                const forceBtn = document.createElement('button');
                forceBtn.className = 'secondary';
                forceBtn.textContent = 'Забрать';
                forceBtn.title = `Принудительно считать и отправить последний ответ от ${m.agentId}`;
                forceBtn.addEventListener('click', async () => {
                    showStatus('');
                    const res = await sendBgMessage({
                        action: 'TRIGGER_MEMBER_MANUALLY',
                        groupId: group.id,
                        agentId: m.agentId
                    });
                    if (!res.ok) showStatus(res.error);
                });

                const mailBtn = document.createElement('button');
                mailBtn.className = 'secondary';
                mailBtn.textContent = 'Письмо';
                mailBtn.title = `Отправить ручное письмо агенту ${m.agentId}`;
                mailBtn.addEventListener('click', () => {
                    if (manualMailState && manualMailState.groupId === group.id && manualMailState.agentId === m.agentId) {
                        manualMailState = null;
                    } else {
                        manualMailState = { groupId: group.id, agentId: m.agentId, text: '' };
                    }
                    savePopupDraft();
                    renderGroups(groups);
                    if (manualMailState) {
                        const el = groupsList.querySelector('input[data-inline-mail-input="1"]');
                        if (el) el.focus();
                    }
                });

                btns.appendChild(focusBtn);
                btns.appendChild(forceBtn);
                btns.appendChild(mailBtn);

                if (statusVal !== 'idle' || m.lastError || (m.inbox && m.inbox.length > 0)) {
                    const resetBtn = document.createElement('button');
                    resetBtn.className = 'secondary';
                    resetBtn.textContent = '↻';
                    resetBtn.title = 'Сбросить статус в ОЖИДАЕТ и повторить доставку очереди';
                    resetBtn.addEventListener('click', async () => {
                        showStatus('');
                        const res = await sendBgMessage({
                            action: 'RESET_MEMBER_STATUS',
                            groupId: group.id,
                            agentId: m.agentId,
                            clearInbox: false
                        });
                        if (!res.ok) showStatus(res.error);
                    });
                    btns.appendChild(resetBtn);
                }

                const editBtn = document.createElement('button');
                editBtn.className = 'secondary';
                editBtn.textContent = '✎';
                editBtn.title = 'Заменить вкладку или удалить участника';
                editBtn.addEventListener('click', async () => {
                    showStatus('');
                    await loadTabs();
                    if (replaceMemberDraft && replaceMemberDraft.groupId === group.id && replaceMemberDraft.agentId === m.agentId) {
                        replaceMemberDraft = null;
                    } else {
                        replaceMemberDraft = { groupId: group.id, agentId: m.agentId, tabId: null };
                    }
                    savePopupDraft();
                    renderGroups(groups);
                });
                btns.appendChild(editBtn);

                rowTop.appendChild(main);
                rowTop.appendChild(btns);
                row.appendChild(rowTop);

                if (manualMailState && manualMailState.groupId === group.id && manualMailState.agentId === m.agentId) {
                    const box = document.createElement('div');
                    box.className = 'inline-mail-box';

                    const input = document.createElement('input');
                    input.type = 'text';
                    input.dataset.inlineMailInput = '1';
                    input.placeholder = `Сообщение для ${m.agentId}...`;
                    input.value = manualMailState.text || '';
                    input.addEventListener('input', () => {
                        if (manualMailState) {
                            manualMailState.text = input.value;
                            savePopupDraft();
                        }
                    });

                    const sendBtn = document.createElement('button');
                    sendBtn.className = 'primary';
                    sendBtn.textContent = 'Отправить';

                    const cancelBtn = document.createElement('button');
                    cancelBtn.className = 'secondary';
                    cancelBtn.textContent = '×';

                    const doSend = async () => {
                        const txt = input.value.trim();
                        if (!txt) return;
                        sendBtn.disabled = true;
                        try {
                            const res = await sendBgMessage({
                                action: 'SEND_MANUAL_MAIL',
                                groupId: group.id,
                                targetAgentId: m.agentId,
                                text: txt
                            });
                            if (!res.ok) {
                                showStatus(res.error);
                                return;
                            }
                            manualMailState = null;
                            savePopupDraft();
                            renderGroups(groups);
                        } finally {
                            sendBtn.disabled = false;
                        }
                    };

                    input.addEventListener('keydown', (e) => {
                        if (e.key === 'Enter') doSend();
                        if (e.key === 'Escape') {
                            manualMailState = null;
                            savePopupDraft();
                            renderGroups(groups);
                        }
                    });
                    sendBtn.addEventListener('click', doSend);
                    cancelBtn.addEventListener('click', () => {
                        manualMailState = null;
                        savePopupDraft();
                        renderGroups(groups);
                    });

                    box.appendChild(input);
                    box.appendChild(sendBtn);
                    box.appendChild(cancelBtn);
                    row.appendChild(box);

                    if (wasTypingInlineMail) {
                        inputToRefocus = input;
                    }
                }

                if (replaceMemberDraft && replaceMemberDraft.groupId === group.id && replaceMemberDraft.agentId === m.agentId) {
                    const repBox = document.createElement('div');
                    repBox.className = 'inline-replace-box';

                    const otherUsedTabs = new Set(
                        (group.members || []).filter((x) => x.agentId !== m.agentId).map((x) => x.tabId)
                    );
                    const candidateTabs = availableHttpTabs.filter((t) => !otherUsedTabs.has(t.id));

                    const repRow1 = document.createElement('div');
                    repRow1.className = 'row';

                    const repSel = document.createElement('select');
                    if (candidateTabs.length === 0) {
                        const opt = document.createElement('option');
                        opt.value = '';
                        opt.text = 'Нет свободных вкладок';
                        repSel.add(opt);
                    } else {
                        for (const t of candidateTabs) {
                            const opt = document.createElement('option');
                            opt.value = String(t.id);
                            opt.text = formatTabLabel(t);
                            repSel.add(opt);
                        }
                        if (replaceMemberDraft.tabId && candidateTabs.some((t) => t.id === replaceMemberDraft.tabId)) {
                            repSel.value = String(replaceMemberDraft.tabId);
                        } else {
                            replaceMemberDraft.tabId = candidateTabs[0].id;
                            repSel.value = String(candidateTabs[0].id);
                        }
                    }
                    repSel.addEventListener('change', () => {
                        if (replaceMemberDraft) {
                            replaceMemberDraft.tabId = parseInt(repSel.value, 10);
                            savePopupDraft();
                        }
                    });

                    const repApplyBtn = document.createElement('button');
                    repApplyBtn.className = 'primary';
                    repApplyBtn.textContent = 'Сменить вкладку';
                    repApplyBtn.disabled = candidateTabs.length === 0;
                    repApplyBtn.addEventListener('click', async () => {
                        showStatus('');
                        const chosenTabId = parseInt(repSel.value, 10);
                        if (Number.isNaN(chosenTabId)) return;
                        const permOk = await ensureHostPermissionsForTabIds([chosenTabId]);
                        if (!permOk) {
                            showStatus('Не выдано разрешение на доступ к сайту выбранной вкладки.');
                            return;
                        }
                        repApplyBtn.disabled = true;
                        try {
                            const res = await sendBgMessage({
                                action: 'REPLACE_MEMBER_TAB',
                                groupId: group.id,
                                agentId: m.agentId,
                                newTabId: chosenTabId
                            });
                            if (!res.ok) {
                                showStatus(res.error);
                                return;
                            }
                            replaceMemberDraft = null;
                            savePopupDraft();
                        } finally {
                            repApplyBtn.disabled = false;
                        }
                    });

                    const repCancelBtn = document.createElement('button');
                    repCancelBtn.className = 'secondary';
                    repCancelBtn.textContent = '×';
                    repCancelBtn.addEventListener('click', () => {
                        replaceMemberDraft = null;
                        savePopupDraft();
                        renderGroups(groups);
                    });

                    repRow1.appendChild(repSel);
                    repRow1.appendChild(repApplyBtn);
                    repRow1.appendChild(repCancelBtn);
                    repBox.appendChild(repRow1);

                    if ((group.members || []).length > 2 || (m.inbox && m.inbox.length > 0)) {
                        const repRow2 = document.createElement('div');
                        repRow2.className = 'row';

                        if (m.inbox && m.inbox.length > 0) {
                            const clearQBtn = document.createElement('button');
                            clearQBtn.className = 'secondary';
                            clearQBtn.textContent = `Очистить очередь (${m.inbox.length})`;
                            clearQBtn.addEventListener('click', async () => {
                                showStatus('');
                                const res = await sendBgMessage({
                                    action: 'RESET_MEMBER_STATUS',
                                    groupId: group.id,
                                    agentId: m.agentId,
                                    clearInbox: true
                                });
                                if (!res.ok) showStatus(res.error);
                            });
                            repRow2.appendChild(clearQBtn);
                        }

                        if ((group.members || []).length > 2) {
                            const rmMemberBtn = document.createElement('button');
                            rmMemberBtn.className = 'danger';
                            rmMemberBtn.textContent = `Удалить ${m.agentId}`;
                            rmMemberBtn.addEventListener('click', async () => {
                                showStatus('');
                                const res = await sendBgMessage({
                                    action: 'REMOVE_GROUP_MEMBER',
                                    groupId: group.id,
                                    agentId: m.agentId
                                });
                                if (!res.ok) {
                                    showStatus(res.error);
                                    return;
                                }
                                replaceMemberDraft = null;
                                savePopupDraft();
                            });
                            repRow2.appendChild(rmMemberBtn);
                        }

                        repBox.appendChild(repRow2);
                    }

                    row.appendChild(repBox);
                }

                card.appendChild(row);
            }

            // Инлайн-форма постановки задачи всей группе (роли агенты знают сами)
            if (groupTaskDraft && groupTaskDraft.groupId === group.id) {
                const taskBox = document.createElement('div');
                taskBox.className = 'inline-task-box';

                const taskInput = document.createElement('textarea');
                taskInput.dataset.inlineGroupTask = '1';
                taskInput.placeholder = 'Опишите только саму задачу — принимающие сами её обсудят и раздадут исполнителям...';
                taskInput.value = groupTaskDraft.text || '';
                taskInput.addEventListener('input', () => {
                    if (groupTaskDraft) {
                        groupTaskDraft.text = taskInput.value;
                        savePopupDraft();
                    }
                });

                const tRow = document.createElement('div');
                tRow.className = 'row';

                const tSel = document.createElement('select');
                tSel.style.flex = '1';
                const optFirst = document.createElement('option');
                optFirst.value = '__first_decider__';
                optFirst.text = 'Главному принимающему (он обсудит с остальными)';
                const optAll = document.createElement('option');
                optAll.value = '__all_deciders__';
                optAll.text = 'Сразу всем принимающим';
                tSel.add(optFirst);
                tSel.add(optAll);
                tSel.value = groupTaskDraft.targetMode === '__all_deciders__' ? '__all_deciders__' : '__first_decider__';
                tSel.addEventListener('change', () => {
                    if (groupTaskDraft) {
                        groupTaskDraft.targetMode = tSel.value;
                        savePopupDraft();
                    }
                });

                const tSendBtn = document.createElement('button');
                tSendBtn.className = 'primary';
                tSendBtn.textContent = 'Запустить';

                const tCloseBtn = document.createElement('button');
                tCloseBtn.className = 'secondary';
                tCloseBtn.textContent = '×';

                const submitTask = async () => {
                    const txt = taskInput.value.trim();
                    if (!txt) {
                        showStatus('Введите текст задачи.');
                        return;
                    }
                    showStatus('');
                    const permOk = await ensureHostPermissionsForTabIds((group.members || []).map((m) => m.tabId));
                    if (!permOk) {
                        showStatus('Не выдано разрешение на доступ к сайту вкладок группы.');
                        return;
                    }
                    tSendBtn.disabled = true;
                    try {
                        const res = await sendBgMessage({
                            action: 'SEND_GROUP_TASK',
                            groupId: group.id,
                            targetMode: tSel.value,
                            text: txt
                        });
                        if (!res.ok) {
                            showStatus(res.error);
                            return;
                        }
                        groupTaskDraft = null;
                        savePopupDraft();
                    } finally {
                        tSendBtn.disabled = false;
                    }
                };

                tSendBtn.addEventListener('click', submitTask);
                tCloseBtn.addEventListener('click', () => {
                    groupTaskDraft = null;
                    savePopupDraft();
                    renderGroups(groups);
                });

                tRow.appendChild(tSel);
                tRow.appendChild(tSendBtn);
                tRow.appendChild(tCloseBtn);
                taskBox.appendChild(taskInput);
                taskBox.appendChild(tRow);
                card.appendChild(taskBox);

                if (wasTypingGroupTask) {
                    inputToRefocus = taskInput;
                }
            }

            // Инлайн-форма добавления нового агента в уже созданную группу
            if (addMemberDraft && addMemberDraft.groupId === group.id) {
                const addBox = document.createElement('div');
                addBox.className = 'inline-add-box';

                const usedTabs = new Set((group.members || []).map((m) => m.tabId));
                const freeTabs = availableHttpTabs.filter((t) => !usedTabs.has(t.id));

                const r1 = document.createElement('div');
                r1.className = 'row';

                const tabSel = document.createElement('select');
                tabSel.style.flex = '1';
                if (freeTabs.length === 0) {
                    const opt = document.createElement('option');
                    opt.value = '';
                    opt.text = 'Нет свободных вкладок';
                    tabSel.add(opt);
                } else {
                    for (const t of freeTabs) {
                        const opt = document.createElement('option');
                        opt.value = String(t.id);
                        opt.text = formatTabLabel(t);
                        tabSel.add(opt);
                    }
                    if (addMemberDraft.tabId && freeTabs.some((t) => t.id === addMemberDraft.tabId)) {
                        tabSel.value = String(addMemberDraft.tabId);
                    } else {
                        addMemberDraft.tabId = freeTabs[0].id;
                        tabSel.value = String(freeTabs[0].id);
                    }
                }
                tabSel.addEventListener('change', () => {
                    if (addMemberDraft) {
                        addMemberDraft.tabId = parseInt(tabSel.value, 10);
                        savePopupDraft();
                    }
                });

                const activeBtn = document.createElement('button');
                activeBtn.className = 'btn-small';
                activeBtn.textContent = 'Активная';
                activeBtn.addEventListener('click', async () => {
                    const tabs = await chrome.tabs.query({ active: true, currentWindow: true });
                    if (tabs?.[0] && freeTabs.some((t) => t.id === tabs[0].id)) {
                        tabSel.value = String(tabs[0].id);
                        if (addMemberDraft) {
                            addMemberDraft.tabId = tabs[0].id;
                            savePopupDraft();
                        }
                    } else {
                        showStatus('Текущая активная вкладка уже в этой группе или не http/https.');
                    }
                });

                r1.appendChild(tabSel);
                r1.appendChild(activeBtn);

                const r2 = document.createElement('div');
                r2.className = 'row';

                const idInput = document.createElement('input');
                idInput.type = 'text';
                idInput.dataset.inlineAddId = '1';
                idInput.placeholder = 'Позывной (напр. tester)';
                idInput.style.width = '145px';
                idInput.value = addMemberDraft.agentId || '';

                const rSel = document.createElement('select');
                rSel.style.flex = '1';
                const optDec = document.createElement('option');
                optDec.value = 'decider';
                optDec.text = 'Решения';
                const optExec = document.createElement('option');
                optExec.value = 'executor';
                optExec.text = 'Исполнитель';
                rSel.add(optDec);
                rSel.add(optExec);
                rSel.value = addMemberDraft.role || 'executor';

                idInput.addEventListener('input', () => {
                    if (addMemberDraft) {
                        addMemberDraft.agentId = idInput.value;
                        addMemberDraft.dirtyId = idInput.value.trim().length > 0;
                        savePopupDraft();
                    }
                });
                rSel.addEventListener('change', () => {
                    if (addMemberDraft) {
                        addMemberDraft.role = rSel.value;
                        if (!addMemberDraft.dirtyId) {
                            const suggested = suggestGroupMemberId(group, rSel.value);
                            addMemberDraft.agentId = suggested;
                            idInput.value = suggested;
                        }
                        savePopupDraft();
                    }
                });

                const confirmBtn = document.createElement('button');
                confirmBtn.className = 'primary';
                confirmBtn.style.width = 'auto';
                confirmBtn.textContent = 'Добавить';
                confirmBtn.disabled = freeTabs.length === 0;
                confirmBtn.addEventListener('click', async () => {
                    showStatus('');
                    const chosenTabId = parseInt(tabSel.value, 10);
                    const chosenId = idInput.value.trim();
                    if (Number.isNaN(chosenTabId)) {
                        showStatus('Нет свободной вкладки для добавления.');
                        return;
                    }
                    const permOk = await ensureHostPermissionsForTabIds([chosenTabId]);
                    if (!permOk) {
                        showStatus('Не выдано разрешение на доступ к сайту выбранной вкладки.');
                        return;
                    }
                    confirmBtn.disabled = true;
                    try {
                        const res = await sendBgMessage({
                            action: 'ADD_GROUP_MEMBER',
                            groupId: group.id,
                            tabId: chosenTabId,
                            agentId: chosenId,
                            role: rSel.value
                        });
                        if (!res.ok) {
                            showStatus(res.error);
                            return;
                        }
                        addMemberDraft = null;
                        savePopupDraft();
                    } finally {
                        confirmBtn.disabled = freeTabs.length === 0;
                    }
                });

                const closeAddBtn = document.createElement('button');
                closeAddBtn.className = 'secondary';
                closeAddBtn.style.width = 'auto';
                closeAddBtn.textContent = '×';
                closeAddBtn.addEventListener('click', () => {
                    addMemberDraft = null;
                    savePopupDraft();
                    renderGroups(groups);
                });

                r2.appendChild(idInput);
                r2.appendChild(rSel);
                r2.appendChild(confirmBtn);
                r2.appendChild(closeAddBtn);

                addBox.appendChild(r1);
                addBox.appendChild(r2);
                card.appendChild(addBox);

                if (wasTypingAddId) {
                    inputToRefocus = idInput;
                }
            }

            if (group.lastNotice) {
                const noticeEl = document.createElement('div');
                noticeEl.className = 'group-notice';
                noticeEl.textContent = group.lastNotice;
                card.appendChild(noticeEl);
            }

            if (group.mailLog && group.mailLog.length > 0) {
                const isExpanded = expandedGroupLogs.has(group.id);
                const logWrap = document.createElement('div');
                logWrap.className = 'mail-log-wrap';

                const logHead = document.createElement('div');
                logHead.className = 'mail-log-head';

                const logTitle = document.createElement('span');
                logTitle.textContent = `История писем (${group.mailLog.length})`;

                const logToggleBtn = document.createElement('button');
                logToggleBtn.className = 'mail-log-toggle';
                logToggleBtn.textContent = isExpanded ? 'Свернуть' : 'Развернуть';
                logToggleBtn.addEventListener('click', () => {
                    if (expandedGroupLogs.has(group.id)) {
                        expandedGroupLogs.delete(group.id);
                    } else {
                        expandedGroupLogs.add(group.id);
                    }
                    savePopupDraft();
                    renderGroups(groups);
                });

                logHead.appendChild(logTitle);
                logHead.appendChild(logToggleBtn);
                logWrap.appendChild(logHead);

                const logList = document.createElement('div');
                logList.className = `mail-log${isExpanded ? ' expanded' : ''}`;
                const visibleCount = isExpanded ? 25 : 5;
                for (const entry of group.mailLog.slice(0, visibleCount)) {
                    const line = document.createElement('div');
                    line.className = 'mail-log-entry';
                    if (isExpanded) {
                        const meta = document.createElement('div');
                        meta.className = 'mail-log-meta';
                        const timeStr = entry.at ? new Date(entry.at).toLocaleTimeString() + ' · ' : '';
                        meta.textContent = `${timeStr}${entry.from} → ${entry.to}`;
                        const body = document.createElement('div');
                        body.textContent = entry.fullText || entry.preview || '';
                        line.appendChild(meta);
                        line.appendChild(body);
                    } else {
                        line.textContent = `${entry.from} → ${entry.to}: ${entry.preview || ''}`;
                    }
                    logList.appendChild(line);
                }
                logWrap.appendChild(logList);
                card.appendChild(logWrap);
            }

            const actions = document.createElement('div');
            actions.className = 'group-actions';

            const taskBtn = document.createElement('button');
            taskBtn.className = 'primary';
            taskBtn.textContent = 'Задача';
            taskBtn.title = 'Отправить задачу в группу — принимающие сами её обсудят и распределят по исполнителям';
            taskBtn.addEventListener('click', () => {
                showStatus('');
                if (groupTaskDraft && groupTaskDraft.groupId === group.id) {
                    groupTaskDraft = null;
                } else {
                    groupTaskDraft = { groupId: group.id, targetMode: '__first_decider__', text: '' };
                }
                savePopupDraft();
                renderGroups(groups);
                if (groupTaskDraft) {
                    const el = groupsList.querySelector('textarea[data-inline-group-task="1"]');
                    if (el) el.focus();
                }
            });

            const linkBtn = document.createElement('button');
            linkBtn.className = 'secondary';
            linkBtn.textContent = 'Связать';
            linkBtn.title = 'Автоматически связать принимающих, если задача или контекст уже есть в чатах';
            linkBtn.addEventListener('click', async () => {
                showStatus('');
                const permOk = await ensureHostPermissionsForTabIds((group.members || []).map((m) => m.tabId));
                if (!permOk) {
                    showStatus('Не выдано разрешение на доступ к сайту вкладок группы.');
                    return;
                }
                const res = await sendBgMessage({ action: 'LINK_GROUP', groupId: group.id });
                if (!res.ok) showStatus(res.error);
            });

            const toggleBtn = document.createElement('button');
            toggleBtn.className = 'toggle';
            toggleBtn.textContent = group.running ? 'Пауза' : 'Продолжить';
            toggleBtn.addEventListener('click', async () => {
                showStatus('');
                const res = await sendBgMessage({ action: 'TOGGLE_GROUP', groupId: group.id });
                if (!res.ok) showStatus(res.error);
            });

            const addAgentBtn = document.createElement('button');
            addAgentBtn.className = 'secondary';
            addAgentBtn.textContent = '+ Агент';
            addAgentBtn.title = 'Добавить нового участника в эту группу (остальные получат уведомление)';
            addAgentBtn.addEventListener('click', async () => {
                showStatus('');
                await loadTabs();
                if (addMemberDraft && addMemberDraft.groupId === group.id) {
                    addMemberDraft = null;
                } else {
                    addMemberDraft = {
                        groupId: group.id,
                        tabId: null,
                        agentId: suggestGroupMemberId(group, 'executor'),
                        role: 'executor',
                        dirtyId: false
                    };
                }
                renderGroups(groups);
                savePopupDraft();
            });

            const copyBtn = document.createElement('button');
            copyBtn.className = 'secondary';
            copyBtn.textContent = 'Промпт';
            copyBtn.title = 'Скопировать список участников и правила [MAIL] в буфер обмена';
            copyBtn.addEventListener('click', async () => {
                try {
                    await navigator.clipboard.writeText(buildGroupPromptText(group));
                    copyBtn.textContent = 'Скопировано!';
                    setTimeout(() => { copyBtn.textContent = 'Промпт'; }, 1200);
                } catch (_) {
                    showStatus('Доступ к буферу обмена запрещён.');
                }
            });

            const removeBtn = document.createElement('button');
            removeBtn.className = 'danger';
            removeBtn.textContent = 'Удалить';
            removeBtn.addEventListener('click', async () => {
                showStatus('');
                if (manualMailState?.groupId === group.id) manualMailState = null;
                if (groupTaskDraft?.groupId === group.id) groupTaskDraft = null;
                if (addMemberDraft?.groupId === group.id) addMemberDraft = null;
                if (replaceMemberDraft?.groupId === group.id) replaceMemberDraft = null;
                expandedGroupLogs.delete(group.id);
                savePopupDraft();
                await sendBgMessage({ action: 'REMOVE_GROUP', groupId: group.id });
            });

            actions.appendChild(taskBtn);
            actions.appendChild(linkBtn);
            actions.appendChild(toggleBtn);
            actions.appendChild(addAgentBtn);
            actions.appendChild(copyBtn);
            actions.appendChild(removeBtn);
            card.appendChild(actions);

            groupsList.appendChild(card);
        }

        if (inputToRefocus) {
            inputToRefocus.focus();
            const len = inputToRefocus.value.length;
            inputToRefocus.setSelectionRange(len, len);
        }
    }

    async function loadAllData() {
        const data = await chrome.storage.local.get(['activePairs', 'groups', 'popupMode']);
        if (data.popupMode === 'group') {
            setActivePopupMode('group', false);
        } else {
            setActivePopupMode('loop', false);
        }
        renderPairs(data.activePairs || {});
        renderGroups(data.groups || {});
    }

    for (const el of [pairPromptInput, groupNameInput, agentIdInput, groupPromptInput]) {
        el.addEventListener('input', savePopupDraft);
    }
    for (const el of [tabASelect, tabBSelect, groupTabSelect, roleSelect, seedTargetSelect]) {
        el.addEventListener('change', savePopupDraft);
    }
    includeRosterCheckbox.addEventListener('change', savePopupDraft);
    autoLinkCheckbox.addEventListener('change', savePopupDraft);

    // Popup закрывается браузером при переключении вкладки — сохраняем черновик заранее.
    window.addEventListener('pagehide', savePopupDraft);
    window.addEventListener('beforeunload', savePopupDraft);

    chrome.storage.onChanged.addListener((changes, areaName) => {
        if (areaName !== 'local') return;
        if (changes.activePairs) {
            renderPairs(changes.activePairs.newValue || {});
        }
        if (changes.groups) {
            renderGroups(changes.groups.newValue || {});
        }
    });

    (async () => {
        await loadTabs();
        await restorePopupDraft();
        renderDraftMembers();
        updateSuggestedId();
        await loadAllData();
    })();
});
