// Фоновый сервис-воркер: два независимых режима (Цикл 2 вкладок + Групповая почта)

const PAIRS_KEY = 'activePairs';
const GROUPS_KEY = 'groups';
const COALESCE_MS = 1200;
const MAX_MAIL_LOG = 40;
const MAX_MAIL_LOG_FULLTEXT = 1500;

let storageQueue = Promise.resolve();
let tabFocusQueue = Promise.resolve();
let recoveryPromise = null;
const deliveryTimers = new Map(); // `${groupId}:${agentId}` -> timeoutId

function sleep(ms) {
    return new Promise((resolve) => setTimeout(resolve, ms));
}

function withTabFocusLock(fn) {
    const next = tabFocusQueue.then(fn, fn);
    tabFocusQueue = next.catch(() => {});
    return next;
}

function enqueueStorageUpdate(mutator) {
    const task = storageQueue.then(async () => {
        const data = await chrome.storage.local.get([PAIRS_KEY, GROUPS_KEY]);
        const state = {
            activePairs: structuredClone(data[PAIRS_KEY] || {}),
            groups: structuredClone(data[GROUPS_KEY] || {})
        };
        const result = await mutator(state);
        await chrome.storage.local.set({
            [PAIRS_KEY]: state.activePairs,
            [GROUPS_KEY]: state.groups
        });
        return result;
    });
    storageQueue = task.catch((err) => {
        console.error('[Arena Bridge BG] Ошибка очереди storage:', err);
    });
    return task;
}

async function getState() {
    await storageQueue;
    const data = await chrome.storage.local.get([PAIRS_KEY, GROUPS_KEY]);
    return {
        activePairs: data[PAIRS_KEY] || {},
        groups: data[GROUPS_KEY] || {}
    };
}

function waitForTabComplete(tabId, timeoutMs = 20000) {
    return new Promise((resolve) => {
        let done = false;
        let timerId = null;

        const cleanup = (ok, reason) => {
            if (done) return;
            done = true;
            if (timerId) clearTimeout(timerId);
            chrome.tabs.onUpdated.removeListener(onUpdated);
            chrome.tabs.onRemoved.removeListener(onRemoved);
            resolve({ ok, reason });
        };

        const onUpdated = (updatedTabId, changeInfo) => {
            if (updatedTabId === tabId && changeInfo.status === 'complete') {
                cleanup(true);
            }
        };

        const onRemoved = (removedTabId) => {
            if (removedTabId === tabId) {
                cleanup(false, 'Вкладка была закрыта во время загрузки.');
            }
        };

        chrome.tabs.onUpdated.addListener(onUpdated);
        chrome.tabs.onRemoved.addListener(onRemoved);

        timerId = setTimeout(() => {
            cleanup(false, 'Превышено время ожидания загрузки вкладки.');
        }, timeoutMs);

        chrome.tabs.get(tabId).then((t) => {
            if (t && t.status === 'complete' && !t.discarded) {
                cleanup(true);
            }
        }).catch(() => cleanup(false, 'Вкладка не найдена.'));
    });
}

function reloadTabAndWait(tabId, timeoutMs = 20000) {
    return new Promise((resolve) => {
        let done = false;
        let sawLoading = false;
        const startedAt = Date.now();
        let timerId = null;

        const cleanup = (ok, reason) => {
            if (done) return;
            done = true;
            if (timerId) clearTimeout(timerId);
            chrome.tabs.onUpdated.removeListener(onUpdated);
            chrome.tabs.onRemoved.removeListener(onRemoved);
            resolve({ ok, reason });
        };

        const onUpdated = (updatedTabId, changeInfo) => {
            if (updatedTabId !== tabId) return;
            if (changeInfo.status === 'loading') {
                sawLoading = true;
            } else if (changeInfo.status === 'complete' && (sawLoading || Date.now() - startedAt > 120)) {
                cleanup(true);
            }
        };

        const onRemoved = (removedTabId) => {
            if (removedTabId === tabId) {
                cleanup(false, 'Вкладка была закрыта во время перезагрузки.');
            }
        };

        chrome.tabs.onUpdated.addListener(onUpdated);
        chrome.tabs.onRemoved.addListener(onRemoved);

        timerId = setTimeout(() => {
            cleanup(false, 'Превышено время ожидания перезагрузки вкладки.');
        }, timeoutMs);

        chrome.tabs.reload(tabId).catch((err) => {
            cleanup(false, `Не удалось перезагрузить вкладку: ${err?.message || err}`);
        });
    });
}

async function preventTabDiscard(tabId) {
    if (!tabId) return;
    try {
        await chrome.tabs.update(tabId, { autoDiscardable: false });
    } catch (_) {}
}

async function ensureContentScriptInjected(tabId) {
    if (!tabId) return { ok: false, error: 'Некорректный ID вкладки' };

    let tab;
    try {
        tab = await chrome.tabs.get(tabId);
    } catch (err) {
        return { ok: false, error: err?.message || `Вкладка #${tabId} не найдена.` };
    }

    const effectiveUrl = tab?.url || tab?.pendingUrl || '';
    if (!effectiveUrl || !/^https?:\/\//i.test(effectiveUrl)) {
        return { ok: false, error: `Неподдерживаемый URL вкладки: ${effectiveUrl || 'неизвестно'}` };
    }

    if (tab.incognito) {
        try {
            const allowedIncognito = await chrome.extension.isAllowedIncognitoAccess();
            if (!allowedIncognito) {
                return {
                    ok: false,
                    error: 'Вкладка открыта в режиме инкогнито. Включите «Разрешить в режиме инкогнито» в настройках расширения.'
                };
            }
        } catch (_) {}
    }

    let originPattern = null;
    try {
        originPattern = `${new URL(effectiveUrl).origin}/*`;
        const hasPerm = await chrome.permissions.contains({ origins: [originPattern] });
        if (!hasPerm) {
            return {
                ok: false,
                error: `Нет разрешения на доступ к ${originPattern}. Откройте opera://extensions и разрешите доступ к сайту.`
            };
        }
    } catch (_) {}

    await preventTabDiscard(tabId);

    if (tab.discarded || tab.status === 'unloaded') {
        const loaded = await reloadTabAndWait(tabId);
        if (!loaded.ok) return { ok: false, error: loaded.reason };
        await sleep(400);
    } else if (tab.status === 'loading') {
        const loaded = await waitForTabComplete(tabId);
        if (!loaded.ok) return { ok: false, error: loaded.reason };
        await sleep(300);
    }

    try {
        const pingRes = await chrome.tabs.sendMessage(tabId, { action: 'PING' });
        if (pingRes && pingRes.ok) return { ok: true };
    } catch (_) {}

    try {
        await chrome.scripting.executeScript({
            target: { tabId },
            files: ['content.js']
        });
        return { ok: true };
    } catch (err) {
        const msg = err?.message || String(err);

        if (/Cannot access contents of the page/i.test(msg)) {
            const loaded = await reloadTabAndWait(tabId);
            if (!loaded.ok) return { ok: false, error: loaded.reason };
            await sleep(500);

            try {
                const pingRes = await chrome.tabs.sendMessage(tabId, { action: 'PING' });
                if (pingRes && pingRes.ok) return { ok: true };
            } catch (_) {}

            try {
                await chrome.scripting.executeScript({
                    target: { tabId },
                    files: ['content.js']
                });
                return { ok: true };
            } catch (retryErr) {
                const retryMsg = retryErr?.message || String(retryErr);
                return {
                    ok: false,
                    error: `Нет доступа к содержимому вкладки (${retryMsg}). Проверьте, что страница открыта без ошибки сети и в настройках браузера разрешён доступ к ${originPattern || 'сайту'}.`
                };
            }
        }

        return { ok: false, error: msg };
    }
}

async function retryInputWithBriefFocus(tabId, payload) {
    return withTabFocusLock(async () => {
        let targetTab;
        try {
            targetTab = await chrome.tabs.get(tabId);
        } catch (err) {
            return { ok: false, error: err?.message || 'Вкладка не найдена.' };
        }
        if (!targetTab || targetTab.active) {
            return null;
        }

        let prevActiveTabId = null;
        try {
            const activeTabs = await chrome.tabs.query({ active: true, windowId: targetTab.windowId });
            if (activeTabs?.[0] && activeTabs[0].id !== tabId) {
                prevActiveTabId = activeTabs[0].id;
            }
        } catch (_) {}

        try {
            await chrome.tabs.update(tabId, { active: true });
            await sleep(1200);
            const response = await chrome.tabs.sendMessage(tabId, payload);
            if (response && typeof response === 'object') {
                return response;
            }
            return { ok: false, error: 'Вкладка не вернула подтверждение после активации.' };
        } catch (err) {
            return { ok: false, error: err?.message || String(err) };
        } finally {
            if (prevActiveTabId) {
                try {
                    await chrome.tabs.update(prevActiveTabId, { active: true });
                } catch (_) {}
            }
        }
    });
}

function shouldRetryWithFocus(payload, response) {
    if (!payload || payload.action !== 'INPUT_AND_SEND') return false;
    if (!response || response.ok !== false) return false;
    const msg = String(response.error || '');
    return /Поле ввода чата не найдено|Кнопка отправки|не подтвердилась/i.test(msg);
}

async function sendToTabWithRetry(tabId, payload) {
    for (let attempt = 0; attempt < 2; attempt++) {
        try {
            const response = await chrome.tabs.sendMessage(tabId, payload);
            if (response && typeof response === 'object') {
                if (shouldRetryWithFocus(payload, response)) {
                    const focusedRes = await retryInputWithBriefFocus(tabId, payload);
                    if (focusedRes) return focusedRes;
                }
                return response;
            }
            throw new Error('Вкладка не вернула подтверждение доставки (пустой ответ).');
        } catch (err) {
            if (attempt === 0) {
                const injected = await ensureContentScriptInjected(tabId);
                if (!injected.ok) {
                    return { ok: false, error: injected.error };
                }
                await sleep(350);
            } else {
                return { ok: false, error: err?.message || String(err) };
            }
        }
    }
    return { ok: false, error: 'Нет ответа от вкладки' };
}

function clearMemberTimer(groupId, agentId) {
    const key = `${groupId}:${agentId}`;
    if (deliveryTimers.has(key)) {
        clearTimeout(deliveryTimers.get(key));
        deliveryTimers.delete(key);
    }
}

function clearGroupTimers(groupId) {
    for (const key of Array.from(deliveryTimers.keys())) {
        if (key.startsWith(`${groupId}:`)) {
            clearTimeout(deliveryTimers.get(key));
            deliveryTimers.delete(key);
        }
    }
}

function pauseConflictingWorkloads(state, tabIdsSet, excludeId) {
    for (const pair of Object.values(state.activePairs)) {
        if (!pair || !pair.running || pair.id === excludeId) continue;
        if (tabIdsSet.has(pair.tabA) || tabIdsSet.has(pair.tabB)) {
            pair.running = false;
            pair.pendingInputNonce = null;
            pair.lastError = 'Пауза: вкладка переключена в другой активный цикл или группу.';
            pair.updatedAt = Date.now();
        }
    }
    for (const group of Object.values(state.groups)) {
        if (!group || !group.running || group.id === excludeId) continue;
        if ((group.members || []).some((m) => tabIdsSet.has(m.tabId))) {
            group.running = false;
            group.lastNotice = 'Пауза: вкладка переключена в другой активный цикл или группу.';
            group.updatedAt = Date.now();
            clearGroupTimers(group.id);
        }
    }
}

// =============================================================================
// РЕЖИМ 1: ЦИКЛ 2 ВКЛАДОК
// =============================================================================

async function dispatchPairInput(pairId, targetTabId, role, text, nonce, turnSeq) {
    const res = await sendToTabWithRetry(targetTabId, {
        action: 'INPUT_AND_SEND',
        mode: 'pair',
        pairId,
        role,
        text,
        nonce,
        turnSeq
    });

    if (!res || res.ok === false) {
        await enqueueStorageUpdate((state) => {
            const pair = state.activePairs[pairId];
            if (!pair || pair.pendingInputNonce !== nonce) return;
            pair.running = false;
            pair.pendingInputNonce = null;
            pair.lastError = `Ошибка отправки во вкладку ${role} (#${targetTabId}): ${res?.error || 'неизвестная ошибка'}`;
            pair.updatedAt = Date.now();
        });
        return { ok: false, error: res?.error || 'Ошибка отправки' };
    }

    await enqueueStorageUpdate((state) => {
        const pair = state.activePairs[pairId];
        if (!pair || pair.pendingInputNonce !== nonce) return;
        pair.pendingInputNonce = null;
        pair.lastError = null;
        pair.updatedAt = Date.now();
    });

    return { ok: true };
}

// =============================================================================
// РЕЖИМ 2: ГРУППОВАЯ ПОЧТА (ПРОТОКОЛ ПИСЕМ И ПЛАНИРОВЩИК)
// =============================================================================

function roleRu(role) {
    if (role === 'decider') return 'решения';
    if (role === 'executor') return 'исполнитель';
    return role;
}

function pushMailLog(group, from, to, body) {
    const raw = String(body || '').trim();
    const compact = raw.replace(/\s+/g, ' ');
    group.mailLog = group.mailLog || [];
    group.mailLog.unshift({
        at: Date.now(),
        from,
        to,
        preview: compact.slice(0, 90),
        fullText: raw.slice(0, MAX_MAIL_LOG_FULLTEXT)
    });
    group.mailLog = group.mailLog.slice(0, MAX_MAIL_LOG);
}

function buildRosterHeader(group, recipient) {
    const deciders = group.members.filter((m) => m.role === 'decider').map((m) => m.agentId);
    const executors = group.members.filter((m) => m.role === 'executor').map((m) => m.agentId);

    const lines = group.members.map((m) => {
        const selfTag = m.agentId === recipient.agentId ? ' [ЭТО ВЫ]' : '';
        const roleDesc = m.role === 'decider'
            ? 'думающий: анализ, обсуждение, критика, принятие решений, постановка задач'
            : 'исполнитель («руки»): практическое выполнение поручений и отчёт';
        return `- ${m.agentId} (${m.role} — ${roleDesc})${selfTag}`;
    });

    const roleProtocol = recipient.role === 'decider'
        ? [
            'Ваши обязанности как принимающего решения (decider):',
            '- Вы — «мозг» команды: анализируйте задачу, вырабатывайте решения, проверяйте гипотезы и контролируйте итог.',
            deciders.length > 1
                ? `- В группе несколько принимающих (${deciders.join(', ')}): активно обсуждайте с ними план, спорьте и критикуйте слабые места через [MAIL], чтобы выработать оптимальное решение.`
                : '- Формируйте план, принимайте решения и проверяйте результаты работы.',
            executors.length > 0
                ? `- Исполнители (${executors.join(', ')}) — ваши «руки». Не выполняйте практическую работу сами: делегируйте подзадачи им через [MAIL] и проверяйте их отчёты. В чатах отдельных участников уже может быть история/контекст — при необходимости сначала опросите их через [MAIL].`
                : '- Координируйте выполнение задачи с участниками группы.',
            '- Когда задача полностью решена и проверена, сформулируйте итоговый ответ пользователю и завершите сообщение тегом [DONE].'
        ]
        : [
            'Ваши обязанности как исполнителя (executor — «руки» команды):',
            '- Вы выполняете конкретные практические поручения принимающих моделей (deciders): правки кода, команды, файлы, поиск, тесты, расчёты.',
            '- Возвращайте чёткий фактический отчёт о результате (или возникших ошибках) отправителю через [MAIL to="..."].',
            '- Не принимайте стратегических решений за команду и не вступайте в бесцельную переписку. Если в вашем чате уже была начата работа до включения почты — опирайтесь на этот контекст и кратко сообщайте статус при запросе.'
        ];

    return [
        '[GROUP_CONTEXT]',
        `Ваш ID: "${recipient.agentId}" (роль: ${recipient.role})`,
        `Группа: "${group.name}"`,
        'Состав команды:',
        ...lines,
        '',
        ...roleProtocol,
        '',
        'Правила связи:',
        '- Входящие сообщения приходят в блоках [MAIL from="ID" role="..." to="..."]...[/MAIL].',
        '- Чтобы отправить письмо участнику (или нескольким сразу), добавьте в ответ блок(и):',
        '[MAIL to="ID_получателя"]',
        'Текст сообщения...',
        '[/MAIL]',
        '- В to можно перечислить несколько ID через запятую (to="id1, id2") или алиасы: to="deciders", to="executors", to="all".',
        '- Не отправляйте [MAIL] только ради благодарности или подтверждения («Ок, понял», «Спасибо») — если ждёте ответов и сейчас нечего поручать, поставьте [WAIT].',
        '[/GROUP_CONTEXT]'
    ].join('\n');
}

function buildRosterUpdateNotice(group, recipient, rosterUpdates) {
    const added = rosterUpdates.filter((u) => u.type !== 'removed');
    const removed = rosterUpdates.filter((u) => u.type === 'removed');

    const parts = ['[GROUP_UPDATE]'];
    if (added.length > 0) {
        parts.push('Добавлен(ы) новый(е) участник(и):');
        for (const u of added) {
            parts.push(`- ${u.agentId} (роль: ${u.role} / ${roleRu(u.role)})`);
        }
    }
    if (removed.length > 0) {
        parts.push('Удалён(ы) участник(и):');
        for (const u of removed) {
            parts.push(`- ${u.agentId} (роль: ${u.role} / ${roleRu(u.role)})`);
        }
    }

    const allLines = group.members.map((m) => {
        const selfTag = m.agentId === recipient.agentId ? ' [ЭТО ВЫ]' : '';
        return `${m.agentId} (${m.role})${selfTag}`;
    });
    parts.push(`Актуальный список участников: ${allLines.join(', ')}.`);
    parts.push('Вы можете отправлять им письма через [MAIL to="ID"]...[/MAIL].');
    parts.push('[/GROUP_UPDATE]');
    return parts.join('\n');
}

function formatIncomingMailBatch(group, recipient, mails, includeRosterHeader, rosterUpdates = []) {
    const blocks = mails.map((mail) => {
        const roleAttr = mail.fromRole ? ` role="${mail.fromRole}"` : '';
        const toAttr = mail.toDisplay ? ` to="${mail.toDisplay}"` : '';
        return `[MAIL from="${mail.from}"${roleAttr}${toAttr}]\n${mail.body}\n[/MAIL]`;
    });

    const parts = [];
    if (includeRosterHeader) {
        parts.push(buildRosterHeader(group, recipient));
    } else if (rosterUpdates && rosterUpdates.length > 0) {
        parts.push(buildRosterUpdateNotice(group, recipient, rosterUpdates));
    }
    parts.push(...blocks);
    return parts.join('\n\n');
}

function resolveRecipients(toRaw, senderId, group) {
    const tokens = String(toRaw || '')
        .split(/[,;\s]+/)
        .map((s) => s.trim())
        .filter(Boolean);

    const targets = new Set();
    const unknown = [];
    const byLowerId = new Map(group.members.map((m) => [m.agentId.toLowerCase(), m.agentId]));

    for (const token of tokens) {
        const low = token.toLowerCase();
        if (['id', 'id_получателя', 'recipient', '...', 'target'].includes(low)) {
            continue;
        }
        if (low === 'all' || low === 'все' || low === '*') {
            for (const m of group.members) {
                if (m.agentId !== senderId) targets.add(m.agentId);
            }
            continue;
        }
        if (low === 'deciders' || low === 'decider') {
            for (const m of group.members) {
                if (m.role === 'decider' && m.agentId !== senderId) targets.add(m.agentId);
            }
            continue;
        }
        if (low === 'executors' || low === 'executor' || low === 'workers') {
            for (const m of group.members) {
                if (m.role === 'executor' && m.agentId !== senderId) targets.add(m.agentId);
            }
            continue;
        }
        if (byLowerId.has(low)) {
            const exactId = byLowerId.get(low);
            if (exactId !== senderId) targets.add(exactId);
        } else {
            unknown.push(token);
        }
    }

    return { targets: Array.from(targets), unknown };
}

function isInsideInlineBackticks(str, index) {
    const lineStart = str.lastIndexOf('\n', index) + 1;
    const beforeOnLine = str.slice(lineStart, index);
    const backticksBefore = (beforeOnLine.match(/`/g) || []).length;
    return !beforeOnLine.trim().startsWith('```') && backticksBefore % 2 === 1;
}

function checkHasDoneOrWaitTag(normalized) {
    const controlRegex = /\[(?:DONE|WAIT)\b[^\]]*\]/gi;
    let m;
    while ((m = controlRegex.exec(normalized)) !== null) {
        if (!isInsideInlineBackticks(normalized, m.index)) {
            return true;
        }
    }
    return false;
}

function parseOutgoingMails(text, senderMember, group) {
    const normalized = String(text || '').replace(/\r\n/g, '\n');
    const tagRegex = /(?:\[|<)MAIL\b([^\]>\n]*)(?:\]|>)((?:(?!(?:\[|<)MAIL\b[^>\]\n]*\bto\s*=)[\s\S])*?)(?:\[|<)\/MAIL(?:\]|>)/gi;

    const mails = [];
    const unknownRecipients = new Set();
    let matchedTagCount = 0;

    let match;
    while ((match = tagRegex.exec(normalized)) !== null) {
        if (isInsideInlineBackticks(normalized, match.index)) continue;

        const attrs = match[1] || '';
        const body = (match[2] || '').trim();
        const toMatch = attrs.match(/\bto\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s\]>]+))/i);
        if (!toMatch) continue;

        const toRaw = (toMatch[1] ?? toMatch[2] ?? toMatch[3] ?? '').trim();
        if (!toRaw || !body || body === 'Текст сообщения...') continue;

        matchedTagCount++;
        const { targets, unknown } = resolveRecipients(toRaw, senderMember.agentId, group);
        for (const u of unknown) unknownRecipients.add(u);
        for (const targetId of targets) {
            mails.push({ to: targetId, toDisplay: targets.join(', '), body });
        }
    }

    const hasDoneOrWaitTag = checkHasDoneOrWaitTag(normalized);

    let usedExecutorFallback = false;
    if (matchedTagCount === 0 && !hasDoneOrWaitTag && senderMember.role === 'executor') {
        const cleanBody = normalized.trim();
        if (cleanBody) {
            const validIds = new Set(group.members.map((m) => m.agentId));
            let fallbackTargets = (senderMember.lastDeliverySenders || []).filter(
                (id) => id !== senderMember.agentId && validIds.has(id)
            );
            if (fallbackTargets.length === 0) {
                fallbackTargets = group.members
                    .filter((m) => m.role === 'decider' && m.agentId !== senderMember.agentId)
                    .map((m) => m.agentId);
            }
            if (fallbackTargets.length === 0) {
                fallbackTargets = group.members
                    .filter((m) => m.agentId !== senderMember.agentId)
                    .map((m) => m.agentId);
            }
            const toDisplay = fallbackTargets.join(', ');
            for (const targetId of fallbackTargets) {
                mails.push({ to: targetId, toDisplay, body: cleanBody });
            }
            usedExecutorFallback = mails.length > 0;
        }
    }

    return {
        mails,
        matchedTagCount,
        hasDoneOrWaitTag,
        usedExecutorFallback,
        unknownRecipients: Array.from(unknownRecipients)
    };
}

function scheduleDelivery(groupId, agentId, delayMs = 0) {
    clearMemberTimer(groupId, agentId);
    const key = `${groupId}:${agentId}`;
    const timerId = setTimeout(() => {
        deliveryTimers.delete(key);
        flushMemberInbox(groupId, agentId);
    }, delayMs);

    deliveryTimers.set(key, timerId);
}

function scheduleReadyDeliveries(group) {
    if (!group || !group.running) return;
    const anyBusy = (group.members || []).some((m) => m.status === 'busy' || m.status === 'sending');

    for (const member of group.members || []) {
        if (member.status === 'idle' && member.inbox && member.inbox.length > 0) {
            const delay = anyBusy ? COALESCE_MS : 0;
            scheduleDelivery(group.id, member.agentId, delay);
        }
    }
}

function restorePendingDelivery(member, nextStatus) {
    if (!member || !member.pendingDelivery) return;
    const pending = member.pendingDelivery;
    member.inbox = [...(pending.batch || []), ...(member.inbox || [])];
    member.pendingRosterUpdates = [
        ...(pending.rosterUpdates || []),
        ...(member.pendingRosterUpdates || [])
    ];
    member.hasReceivedRoster = Boolean(pending.prevHasRoster);
    member.pendingDelivery = null;
    member.pendingInputNonce = null;
    if (nextStatus) {
        member.status = nextStatus;
    }
}

async function flushMemberInbox(groupId, agentId) {
    const prep = await enqueueStorageUpdate((state) => {
        const group = state.groups[groupId];
        if (!group || !group.running) return null;

        const member = group.members.find((m) => m.agentId === agentId);
        if (!member || member.status !== 'idle' || !member.inbox || member.inbox.length === 0) {
            return null;
        }

        const batch = member.inbox.splice(0, member.inbox.length);
        const rosterUpdates = (member.pendingRosterUpdates || []).splice(0);
        const includeRoster = Boolean(group.includeRoster && !member.hasReceivedRoster);
        const formattedText = formatIncomingMailBatch(
            group,
            member,
            batch,
            includeRoster,
            rosterUpdates
        );
        const nonce = `${Date.now()}_${Math.random().toString(36).slice(2, 8)}`;
        const prevHasRoster = Boolean(member.hasReceivedRoster);

        // Сначала ставим 'sending', и только после реальной отправки на странице — 'busy'
        member.status = 'sending';
        member.turnSeq = (member.turnSeq || 0) + 1;
        member.pendingInputNonce = nonce;
        member.lastError = null;
        member.lastDeliverySenders = Array.from(
            new Set(batch.map((m) => m.from).filter((id) => id && id !== 'user' && id !== 'system'))
        );
        member.pendingDelivery = {
            nonce,
            batch,
            rosterUpdates,
            prevHasRoster
        };

        if (includeRoster) member.hasReceivedRoster = true;
        group.updatedAt = Date.now();

        return {
            tabId: member.tabId,
            agentId: member.agentId,
            text: formattedText,
            nonce,
            turnSeq: member.turnSeq
        };
    });

    if (!prep) return { ok: false, error: 'Нет писем для отправки' };

    const res = await sendToTabWithRetry(prep.tabId, {
        action: 'INPUT_AND_SEND',
        mode: 'group',
        groupId,
        agentId: prep.agentId,
        text: prep.text,
        nonce: prep.nonce,
        turnSeq: prep.turnSeq
    });

    if (!res || res.ok === false) {
        await enqueueStorageUpdate((state) => {
            const group = state.groups[groupId];
            if (!group) return;
            const member = group.members.find((m) => m.agentId === prep.agentId);
            if (!member || !member.pendingDelivery || member.pendingDelivery.nonce !== prep.nonce) {
                return;
            }

            restorePendingDelivery(member, group.running ? 'error' : 'idle');
            member.lastError = res?.error || 'Не удалось доставить письмо во вкладку';
            group.updatedAt = Date.now();
        });
        return { ok: false, error: res?.error || 'Ошибка доставки' };
    }

    await enqueueStorageUpdate((state) => {
        const group = state.groups[groupId];
        if (!group) return;
        const member = group.members.find((m) => m.agentId === prep.agentId);
        if (!member || !member.pendingDelivery || member.pendingDelivery.nonce !== prep.nonce) {
            return;
        }

        if (group.running) {
            member.status = 'busy';
        } else {
            member.status = 'idle';
        }
        member.pendingDelivery = null;
        member.pendingInputNonce = null;
        member.lastError = null;
        group.updatedAt = Date.now();
    });

    return { ok: true };
}

function enqueueTaskForGroup(group, targetMode, text) {
    let targets = [];
    if (targetMode === '__all_deciders__') {
        targets = group.members.filter((m) => m.role === 'decider');
    } else if (targetMode && targetMode !== '__first_decider__') {
        const found = group.members.find((m) => m.agentId === targetMode);
        if (found) targets = [found];
    }
    if (targets.length === 0) {
        const firstDecider = group.members.find((m) => m.role === 'decider');
        targets = [firstDecider || group.members[0]];
    }

    const toDisplay = targets.map((t) => t.agentId).join(', ');
    for (const target of targets) {
        target.inbox.push({
            id: `mail_${Date.now()}_${Math.random().toString(36).slice(2, 6)}`,
            from: 'user',
            fromRole: 'user',
            to: target.agentId,
            toDisplay,
            body: text.trim(),
            timestamp: Date.now()
        });
        if (target.status === 'error') {
            target.status = 'idle';
            target.lastError = null;
        }
    }
    pushMailLog(group, 'пользователь', toDisplay, text.trim());
}

function enqueueLinkKickoffForGroup(group) {
    let targets = group.members.filter((m) => m.role === 'decider');
    if (targets.length === 0) targets = [group.members[0]];

    const toDisplay = targets.map((t) => t.agentId).join(', ');
    const kickoffText = [
        'Командная почта активирована.',
        'Изучите свои роли и состав команды в [GROUP_CONTEXT].',
        '- Если в вашем чате уже есть сформулированная задача или наработки — передайте суть другим принимающим (deciders), критически обсудите подход и распределите подзадачи исполнителям (executors).',
        '- Если ваш чат новый, но у других участников или исполнителей уже есть контекст проекта — запросите у них текущий статус через [MAIL].',
        '- Если задача ещё не поставлена ни в одном чате — ответьте [WAIT] и ожидайте задачу.'
    ].join('\n');

    for (const target of targets) {
        target.inbox.push({
            id: `mail_${Date.now()}_${Math.random().toString(36).slice(2, 6)}`,
            from: 'system',
            fromRole: 'system',
            to: target.agentId,
            toDisplay,
            body: kickoffText,
            timestamp: Date.now()
        });
        if (target.status === 'error') {
            target.status = 'idle';
            target.lastError = null;
        }
    }
    pushMailLog(group, 'система', toDisplay, 'Инициация связи между участниками');
}

function runStartupRecoveryOnce() {
    if (recoveryPromise) return recoveryPromise;
    recoveryPromise = enqueueStorageUpdate((state) => {
        for (const pair of Object.values(state.activePairs)) {
            if (pair && pair.running) {
                preventTabDiscard(pair.tabA);
                preventTabDiscard(pair.tabB);
            }
        }
        for (const group of Object.values(state.groups)) {
            if (!group) continue;
            for (const m of group.members || []) {
                if (m.pendingDelivery) {
                    restorePendingDelivery(m, 'idle');
                    m.lastError = null;
                } else if (m.status === 'sending') {
                    m.status = 'idle';
                    m.pendingInputNonce = null;
                }
                if (group.running) {
                    preventTabDiscard(m.tabId);
                }
            }
            if (group.running) {
                scheduleReadyDeliveries(group);
            }
        }
    });
    return recoveryPromise;
}

chrome.runtime.onStartup.addListener(() => {
    runStartupRecoveryOnce();
});

runStartupRecoveryOnce();

// =============================================================================
// ОТСЛЕЖИВАНИЕ ЗАКРЫТИЯ ВКЛАДОК
// =============================================================================

chrome.tabs.onRemoved.addListener((closedTabId) => {
    enqueueStorageUpdate((state) => {
        for (const pair of Object.values(state.activePairs)) {
            if (pair && (pair.tabA === closedTabId || pair.tabB === closedTabId) && pair.running) {
                pair.running = false;
                pair.pendingInputNonce = null;
                pair.lastError = `Вкладка #${closedTabId} была закрыта.`;
                pair.updatedAt = Date.now();
            }
        }
        for (const group of Object.values(state.groups)) {
            let touched = false;
            for (const member of group.members || []) {
                if (member.tabId === closedTabId) {
                    clearMemberTimer(group.id, member.agentId);
                    restorePendingDelivery(member, 'error');
                    member.status = 'error';
                    member.pendingInputNonce = null;
                    member.lastError = `Вкладка #${closedTabId} была закрыта.`;
                    touched = true;
                }
            }
            if (touched) {
                group.lastNotice = `Вкладка участника #${closedTabId} была закрыта.`;
                group.updatedAt = Date.now();
            }
        }
    });
});

// =============================================================================
// МАРШРУТИЗАТОР СООБЩЕНИЙ
// =============================================================================

chrome.runtime.onMessage.addListener((request, sender, sendResponse) => {
    (async () => {
        await runStartupRecoveryOnce();

        if (request.action === 'GET_MY_TAB_ID') {
            sendResponse({ tabId: sender.tab ? sender.tab.id : null });
            return;
        }

        // -------------------- РЕЖИМ 1: ЦИКЛ 2 ВКЛАДОК --------------------

        if (request.action === 'CREATE_PAIR') {
            const { tabA, tabB, initialPrompt } = request;
            if (!tabA || !tabB || tabA === tabB) {
                sendResponse({ ok: false, error: 'Вкладка A и Вкладка B должны быть разными.' });
                return;
            }

            const [pingA, pingB] = await Promise.all([
                sendToTabWithRetry(tabA, { action: 'PING' }),
                sendToTabWithRetry(tabB, { action: 'PING' })
            ]);
            if (!pingA.ok) {
                sendResponse({ ok: false, error: `Вкладка A (#${tabA}): ${pingA.error}` });
                return;
            }
            if (!pingB.ok) {
                sendResponse({ ok: false, error: `Вкладка B (#${tabB}): ${pingB.error}` });
                return;
            }

            const hasInitial = Boolean(initialPrompt && initialPrompt.trim());
            const nonce = hasInitial ? `${Date.now()}_${Math.random().toString(36).slice(2, 8)}` : null;
            const pairId = `pair_${Date.now()}`;

            const createdPair = await enqueueStorageUpdate((state) => {
                pauseConflictingWorkloads(state, new Set([tabA, tabB]), pairId);
                state.activePairs[pairId] = {
                    id: pairId,
                    tabA,
                    tabB,
                    running: true,
                    turn: 'A',
                    round: 0,
                    turnSeq: 1,
                    lastForwardedKey: null,
                    pendingInputNonce: nonce,
                    lastError: null,
                    updatedAt: Date.now()
                };
                return state.activePairs[pairId];
            });

            if (hasInitial) {
                const sendRes = await dispatchPairInput(
                    pairId,
                    tabA,
                    'A',
                    initialPrompt.trim(),
                    nonce,
                    createdPair.turnSeq
                );
                sendResponse(sendRes.ok ? { ok: true, pair: createdPair } : sendRes);
            } else {
                await sendToTabWithRetry(tabA, { action: 'SYNC_STATE' });
                sendResponse({ ok: true, pair: createdPair });
            }
            return;
        }

        if (request.action === 'TOGGLE_PAIR') {
            const res = await enqueueStorageUpdate((state) => {
                const pair = state.activePairs[request.pairId];
                if (!pair) return { ok: false, error: 'Пара не найдена.' };

                const nextRunning = !pair.running;
                if (nextRunning) {
                    pauseConflictingWorkloads(state, new Set([pair.tabA, pair.tabB]), pair.id);
                    pair.lastError = null;
                    pair.pendingInputNonce = null;
                } else {
                    pair.pendingInputNonce = null;
                }
                pair.running = nextRunning;
                pair.updatedAt = Date.now();
                return { ok: true, pair };
            });

            if (res.ok && res.pair.running) {
                preventTabDiscard(res.pair.tabA);
                preventTabDiscard(res.pair.tabB);
                const activeTab = res.pair.turn === 'A' ? res.pair.tabA : res.pair.tabB;
                await sendToTabWithRetry(activeTab, { action: 'SYNC_STATE' });
            }
            sendResponse(res);
            return;
        }

        if (request.action === 'REMOVE_PAIR') {
            await enqueueStorageUpdate((state) => {
                delete state.activePairs[request.pairId];
            });
            sendResponse({ ok: true });
            return;
        }

        if (request.action === 'TRIGGER_PAIR_MANUALLY') {
            const { activePairs } = await getState();
            const pair = activePairs[request.pairId];
            if (!pair) {
                sendResponse({ ok: false, error: 'Пара не найдена.' });
                return;
            }
            if (!pair.running) {
                await enqueueStorageUpdate((state) => {
                    const p = state.activePairs[pair.id];
                    if (p) {
                        pauseConflictingWorkloads(state, new Set([p.tabA, p.tabB]), p.id);
                        p.running = true;
                        p.lastError = null;
                        p.pendingInputNonce = null;
                        p.updatedAt = Date.now();
                    }
                });
            }

            const currentTurnTab = pair.turn === 'A' ? pair.tabA : pair.tabB;
            const res = await sendToTabWithRetry(currentTurnTab, {
                action: 'TRIGGER_CHECK',
                mode: 'pair',
                pairId: pair.id,
                role: pair.turn
            });
            if (!res || res.ok === false) {
                await enqueueStorageUpdate((state) => {
                    if (state.activePairs[pair.id]) {
                        state.activePairs[pair.id].lastError = res?.error || 'Ошибка ручного запроса.';
                    }
                });
            }
            sendResponse(res);
            return;
        }

        if (request.action === 'PAIR_FINISHED_TURN') {
            const { pairId, role, messageKey, text, forced } = request;
            if (!text || !text.trim()) {
                sendResponse({ ok: false, error: 'Пустой текст ответа.' });
                return;
            }

            const transition = await enqueueStorageUpdate((state) => {
                const pair = state.activePairs[pairId];
                if (!pair) return { ok: false, error: 'Пара не найдена.' };
                if (!pair.running) return { ok: false, error: 'Пара на паузе.' };
                if (pair.turn !== role) {
                    return { ok: false, error: `Устаревший ход от ${role} (ожидается ${pair.turn}).` };
                }

                const dedupeKey = `${role}:${pair.turnSeq || 0}:${messageKey}`;
                if (!forced && pair.lastForwardedKey === dedupeKey) {
                    return { ok: false, error: 'Дубликат ответа проигнорирован.' };
                }

                const nextTurn = role === 'A' ? 'B' : 'A';
                const targetTabId = role === 'A' ? pair.tabB : pair.tabA;
                const nonce = `${Date.now()}_${Math.random().toString(36).slice(2, 8)}`;

                pair.turn = nextTurn;
                pair.round = (pair.round || 0) + 1;
                pair.turnSeq = (pair.turnSeq || 0) + 1;
                pair.lastForwardedKey = dedupeKey;
                pair.pendingInputNonce = nonce;
                pair.lastError = null;
                pair.updatedAt = Date.now();

                return { ok: true, targetTabId, nextTurn, nonce, turnSeq: pair.turnSeq };
            });

            if (!transition.ok) {
                sendResponse(transition);
                return;
            }

            const sendRes = await dispatchPairInput(
                pairId,
                transition.targetTabId,
                transition.nextTurn,
                text.trim(),
                transition.nonce,
                transition.turnSeq
            );
            sendResponse(sendRes);
            return;
        }

        // -------------------- РЕЖИМ 2: ГРУППОВАЯ ПОЧТА --------------------

        if (request.action === 'CREATE_GROUP') {
            const { name, members, initialTarget, initialPrompt, includeRoster, autoLink } = request;
            if (!Array.isArray(members) || members.length < 2) {
                sendResponse({ ok: false, error: 'Добавьте минимум 2 вкладки для создания группы.' });
                return;
            }

            const idSet = new Set();
            const tabSet = new Set();
            for (const m of members) {
                const cleanId = String(m.agentId || '').trim();
                if (!cleanId || !/^[a-zA-Z0-9_-]+$/.test(cleanId)) {
                    sendResponse({
                        ok: false,
                        error: `Некорректный позывной "${m.agentId}". Используйте латинские буквы, цифры, "_" или "-".`
                    });
                    return;
                }
                const low = cleanId.toLowerCase();
                if (['all', 'все', 'deciders', 'decider', 'executors', 'executor', 'workers', 'user', 'system'].includes(low)) {
                    sendResponse({ ok: false, error: `Позывной "${cleanId}" зарезервирован системой.` });
                    return;
                }
                if (idSet.has(low)) {
                    sendResponse({ ok: false, error: `Позывной "${cleanId}" повторяется в группе.` });
                    return;
                }
                if (tabSet.has(m.tabId)) {
                    sendResponse({ ok: false, error: `Вкладка #${m.tabId} добавлена дважды.` });
                    return;
                }
                idSet.add(low);
                tabSet.add(m.tabId);
            }

            const pings = await Promise.all(
                members.map(async (m) => ({
                    member: m,
                    res: await sendToTabWithRetry(m.tabId, { action: 'PING' })
                }))
            );
            const failed = pings.find((p) => !p.res.ok);
            if (failed) {
                sendResponse({
                    ok: false,
                    error: `Вкладка #${failed.member.tabId} (${failed.member.agentId}): ${failed.res.error}`
                });
                return;
            }

            const groupId = `grp_${Date.now()}`;
            const hasSeed = Boolean(initialPrompt && initialPrompt.trim());

            const created = await enqueueStorageUpdate((state) => {
                pauseConflictingWorkloads(state, tabSet, groupId);

                const normalizedMembers = members.map((m) => ({
                    agentId: m.agentId.trim(),
                    tabId: m.tabId,
                    role: m.role === 'executor' ? 'executor' : 'decider',
                    status: 'idle',
                    turnSeq: 0,
                    pendingInputNonce: null,
                    pendingDelivery: null,
                    hasReceivedRoster: false,
                    pendingRosterUpdates: [],
                    lastDeliverySenders: [],
                    lastForwardedKey: null,
                    consecutiveBounces: 0,
                    lastError: null,
                    inbox: []
                }));

                const group = {
                    id: groupId,
                    name: (name || '').trim() || `Группа #${groupId.slice(-4)}`,
                    running: true,
                    includeRoster: includeRoster !== false,
                    round: 0,
                    mailLog: [],
                    lastNotice: null,
                    updatedAt: Date.now(),
                    members: normalizedMembers
                };

                if (hasSeed) {
                    enqueueTaskForGroup(group, initialTarget, initialPrompt);
                } else if (autoLink) {
                    enqueueLinkKickoffForGroup(group);
                }

                state.groups[groupId] = group;
                return group;
            });

            scheduleReadyDeliveries(created);
            sendResponse({ ok: true, group: created });
            return;
        }

        if (request.action === 'SEND_GROUP_TASK') {
            const { groupId, targetMode, text } = request;
            if (!text || !text.trim()) {
                sendResponse({ ok: false, error: 'Введите текст задачи.' });
                return;
            }

            const res = await enqueueStorageUpdate((state) => {
                const group = state.groups[groupId];
                if (!group) return { ok: false, error: 'Группа не найдена.' };

                const tabSet = new Set((group.members || []).map((m) => m.tabId));
                pauseConflictingWorkloads(state, tabSet, group.id);

                enqueueTaskForGroup(group, targetMode || '__first_decider__', text);
                group.running = true;
                group.lastNotice = null;
                group.updatedAt = Date.now();
                return { ok: true, group };
            });

            if (res.ok) {
                for (const m of res.group.members) preventTabDiscard(m.tabId);
                scheduleReadyDeliveries(res.group);
            }
            sendResponse(res);
            return;
        }

        if (request.action === 'LINK_GROUP') {
            const { groupId } = request;
            const res = await enqueueStorageUpdate((state) => {
                const group = state.groups[groupId];
                if (!group) return { ok: false, error: 'Группа не найдена.' };

                const tabSet = new Set((group.members || []).map((m) => m.tabId));
                pauseConflictingWorkloads(state, tabSet, group.id);

                enqueueLinkKickoffForGroup(group);
                group.running = true;
                group.lastNotice = 'Отправлена инициация связи принимающим (deciders).';
                group.updatedAt = Date.now();
                return { ok: true, group };
            });

            if (res.ok) {
                for (const m of res.group.members) preventTabDiscard(m.tabId);
                scheduleReadyDeliveries(res.group);
            }
            sendResponse(res);
            return;
        }

        if (request.action === 'ADD_GROUP_MEMBER') {
            const { groupId, tabId, agentId, role } = request;
            const cleanId = String(agentId || '').trim();
            const cleanRole = role === 'executor' ? 'executor' : 'decider';

            if (!groupId || !tabId) {
                sendResponse({ ok: false, error: 'Не указана группа или вкладка.' });
                return;
            }
            if (!cleanId || !/^[a-zA-Z0-9_-]+$/.test(cleanId)) {
                sendResponse({
                    ok: false,
                    error: `Некорректный позывной "${agentId}". Используйте латинские буквы, цифры, "_" или "-".`
                });
                return;
            }
            if (['all', 'все', 'deciders', 'decider', 'executors', 'executor', 'workers', 'user', 'system'].includes(cleanId.toLowerCase())) {
                sendResponse({ ok: false, error: `Позывной "${cleanId}" зарезервирован системой.` });
                return;
            }

            const { groups } = await getState();
            const existingGroup = groups[groupId];
            if (!existingGroup) {
                sendResponse({ ok: false, error: 'Группа не найдена.' });
                return;
            }
            if (existingGroup.members.some((m) => m.agentId.toLowerCase() === cleanId.toLowerCase())) {
                sendResponse({ ok: false, error: `Позывной "${cleanId}" уже есть в этой группе.` });
                return;
            }
            if (existingGroup.members.some((m) => m.tabId === tabId)) {
                sendResponse({ ok: false, error: `Вкладка #${tabId} уже состоит в этой группе.` });
                return;
            }

            const pingRes = await sendToTabWithRetry(tabId, { action: 'PING' });
            if (!pingRes.ok) {
                sendResponse({ ok: false, error: `Вкладка #${tabId} (${cleanId}): ${pingRes.error}` });
                return;
            }

            const addRes = await enqueueStorageUpdate((state) => {
                const group = state.groups[groupId];
                if (!group) return { ok: false, error: 'Группа не найдена.' };
                if (group.members.some((m) => m.agentId.toLowerCase() === cleanId.toLowerCase())) {
                    return { ok: false, error: `Позывной "${cleanId}" уже есть в этой группе.` };
                }
                if (group.members.some((m) => m.tabId === tabId)) {
                    return { ok: false, error: `Вкладка #${tabId} уже состоит в этой группе.` };
                }

                if (group.running) {
                    pauseConflictingWorkloads(state, new Set([tabId]), group.id);
                }

                const newMember = {
                    agentId: cleanId,
                    tabId,
                    role: cleanRole,
                    status: 'idle',
                    turnSeq: 0,
                    pendingInputNonce: null,
                    pendingDelivery: null,
                    hasReceivedRoster: false,
                    pendingRosterUpdates: [],
                    lastDeliverySenders: [],
                    lastForwardedKey: null,
                    consecutiveBounces: 0,
                    lastError: null,
                    inbox: []
                };

                for (const m of group.members) {
                    if (m.hasReceivedRoster || !group.includeRoster) {
                        m.pendingRosterUpdates = m.pendingRosterUpdates || [];
                        m.pendingRosterUpdates.push({
                            type: 'added',
                            agentId: newMember.agentId,
                            role: newMember.role,
                            addedAt: Date.now()
                        });
                    }
                }

                group.members.push(newMember);
                pushMailLog(group, 'система', 'группа', `+ добавлен ${newMember.agentId} (${roleRu(cleanRole)})`);
                group.lastNotice = `Добавлен участник ${newMember.agentId}. Остальные агенты получат уведомление со следующим письмом.`;
                group.updatedAt = Date.now();
                return { ok: true, group };
            });

            if (addRes.ok) {
                await sendToTabWithRetry(tabId, { action: 'SYNC_STATE' });
            }
            sendResponse(addRes);
            return;
        }

        if (request.action === 'REPLACE_MEMBER_TAB') {
            const { groupId, agentId, newTabId } = request;
            if (!groupId || !agentId || !newTabId) {
                sendResponse({ ok: false, error: 'Не указаны группа, участник или новая вкладка.' });
                return;
            }

            const { groups } = await getState();
            const existingGroup = groups[groupId];
            if (!existingGroup) {
                sendResponse({ ok: false, error: 'Группа не найдена.' });
                return;
            }
            const targetMember = existingGroup.members.find((m) => m.agentId === agentId);
            if (!targetMember) {
                sendResponse({ ok: false, error: 'Участник не найден.' });
                return;
            }
            if (existingGroup.members.some((m) => m.tabId === newTabId && m.agentId !== agentId)) {
                sendResponse({ ok: false, error: `Вкладка #${newTabId} уже занята другим участником этой группы.` });
                return;
            }

            const pingRes = await sendToTabWithRetry(newTabId, { action: 'PING' });
            if (!pingRes.ok) {
                sendResponse({ ok: false, error: `Вкладка #${newTabId}: ${pingRes.error}` });
                return;
            }

            clearMemberTimer(groupId, agentId);
            const replaceRes = await enqueueStorageUpdate((state) => {
                const group = state.groups[groupId];
                if (!group) return { ok: false, error: 'Группа не найдена.' };
                const member = group.members.find((m) => m.agentId === agentId);
                if (!member) return { ok: false, error: 'Участник не найден.' };
                if (group.members.some((m) => m.tabId === newTabId && m.agentId !== agentId)) {
                    return { ok: false, error: `Вкладка #${newTabId} уже занята другим участником.` };
                }

                if (group.running) {
                    pauseConflictingWorkloads(state, new Set([newTabId]), group.id);
                }

                restorePendingDelivery(member, 'idle');
                member.tabId = newTabId;
                member.status = 'idle';
                member.pendingInputNonce = null;
                member.hasReceivedRoster = false;
                member.lastError = null;
                group.lastNotice = `Вкладка участника ${agentId} переключена на #${newTabId}.`;
                group.updatedAt = Date.now();
                return { ok: true, group };
            });

            if (replaceRes.ok) {
                await sendToTabWithRetry(newTabId, { action: 'SYNC_STATE' });
                scheduleReadyDeliveries(replaceRes.group);
            }
            sendResponse(replaceRes);
            return;
        }

        if (request.action === 'REMOVE_GROUP_MEMBER') {
            const { groupId, agentId } = request;
            clearMemberTimer(groupId, agentId);

            const res = await enqueueStorageUpdate((state) => {
                const group = state.groups[groupId];
                if (!group) return { ok: false, error: 'Группа не найдена.' };
                if ((group.members || []).length <= 2) {
                    return { ok: false, error: 'В группе должно оставаться минимум 2 участника.' };
                }

                const idx = group.members.findIndex((m) => m.agentId === agentId);
                if (idx === -1) return { ok: false, error: 'Участник не найден.' };
                const [removed] = group.members.splice(idx, 1);

                for (const m of group.members) {
                    if (m.hasReceivedRoster || !group.includeRoster) {
                        m.pendingRosterUpdates = m.pendingRosterUpdates || [];
                        m.pendingRosterUpdates.push({
                            type: 'removed',
                            agentId: removed.agentId,
                            role: removed.role,
                            removedAt: Date.now()
                        });
                    }
                }

                pushMailLog(group, 'система', 'группа', `- удалён ${removed.agentId} (${roleRu(removed.role)})`);
                group.lastNotice = `Участник ${removed.agentId} удалён из группы.`;
                group.updatedAt = Date.now();
                return { ok: true, group };
            });

            sendResponse(res);
            return;
        }

        if (request.action === 'RESET_MEMBER_STATUS') {
            const { groupId, agentId, clearInbox } = request;
            clearMemberTimer(groupId, agentId);

            const res = await enqueueStorageUpdate((state) => {
                const group = state.groups[groupId];
                if (!group) return { ok: false, error: 'Группа не найдена.' };
                const member = group.members.find((m) => m.agentId === agentId);
                if (!member) return { ok: false, error: 'Участник не найден.' };

                restorePendingDelivery(member, 'idle');
                if (clearInbox) {
                    member.inbox = [];
                }
                member.status = 'idle';
                member.pendingInputNonce = null;
                member.lastError = null;
                member.consecutiveBounces = 0;
                group.updatedAt = Date.now();
                return { ok: true, group, tabId: member.tabId };
            });

            if (res.ok) {
                sendToTabWithRetry(res.tabId, { action: 'SYNC_STATE' });
                if (res.group.running) {
                    scheduleReadyDeliveries(res.group);
                }
            }
            sendResponse(res);
            return;
        }

        if (request.action === 'TOGGLE_GROUP') {
            const res = await enqueueStorageUpdate((state) => {
                const group = state.groups[request.groupId];
                if (!group) return { ok: false, error: 'Группа не найдена.' };

                const nextRunning = !group.running;
                if (nextRunning) {
                    const tabSet = new Set((group.members || []).map((m) => m.tabId));
                    pauseConflictingWorkloads(state, tabSet, group.id);
                    for (const m of group.members) {
                        if (m.status === 'error') {
                            m.status = 'idle';
                            m.lastError = null;
                        }
                        m.pendingInputNonce = null;
                    }
                    group.lastNotice = null;
                } else {
                    clearGroupTimers(group.id);
                    for (const m of group.members) {
                        m.pendingInputNonce = null;
                    }
                }
                group.running = nextRunning;
                group.updatedAt = Date.now();
                return { ok: true, group };
            });

            if (res.ok && res.group.running) {
                scheduleReadyDeliveries(res.group);
                for (const m of res.group.members) {
                    preventTabDiscard(m.tabId);
                    sendToTabWithRetry(m.tabId, { action: 'SYNC_STATE' });
                }
            }
            sendResponse(res);
            return;
        }

        if (request.action === 'REMOVE_GROUP') {
            clearGroupTimers(request.groupId);
            await enqueueStorageUpdate((state) => {
                delete state.groups[request.groupId];
            });
            sendResponse({ ok: true });
            return;
        }

        if (request.action === 'TRIGGER_MEMBER_MANUALLY') {
            const { groups } = await getState();
            const group = groups[request.groupId];
            if (!group) {
                sendResponse({ ok: false, error: 'Группа не найдена.' });
                return;
            }
            const member = (group.members || []).find((m) => m.agentId === request.agentId);
            if (!member) {
                sendResponse({ ok: false, error: 'Участник не найден.' });
                return;
            }

            let unpausedGroup = null;
            if (!group.running) {
                unpausedGroup = await enqueueStorageUpdate((state) => {
                    const g = state.groups[group.id];
                    if (g) {
                        const tabSet = new Set((g.members || []).map((m) => m.tabId));
                        pauseConflictingWorkloads(state, tabSet, g.id);
                        g.running = true;
                        g.lastNotice = null;
                        g.updatedAt = Date.now();
                    }
                    return g;
                });
            }

            const res = await sendToTabWithRetry(member.tabId, {
                action: 'TRIGGER_CHECK',
                mode: 'group',
                groupId: group.id,
                agentId: member.agentId
            });
            if (!res || res.ok === false) {
                await enqueueStorageUpdate((state) => {
                    const g = state.groups[group.id];
                    const m = g?.members.find((x) => x.agentId === member.agentId);
                    if (m) m.lastError = res?.error || 'Ошибка ручного запроса.';
                });
            }
            if (unpausedGroup) {
                scheduleReadyDeliveries(unpausedGroup);
            }
            sendResponse(res);
            return;
        }

        if (request.action === 'SEND_MANUAL_MAIL') {
            const { groupId, targetAgentId, text } = request;
            if (!text || !text.trim()) {
                sendResponse({ ok: false, error: 'Сообщение не может быть пустым.' });
                return;
            }
            const res = await enqueueStorageUpdate((state) => {
                const group = state.groups[groupId];
                if (!group) return { ok: false, error: 'Группа не найдена.' };
                const member = group.members.find((m) => m.agentId === targetAgentId);
                if (!member) return { ok: false, error: 'Получатель не найден.' };

                const tabSet = new Set((group.members || []).map((m) => m.tabId));
                pauseConflictingWorkloads(state, tabSet, group.id);

                member.inbox.push({
                    id: `mail_${Date.now()}_${Math.random().toString(36).slice(2, 6)}`,
                    from: 'user',
                    fromRole: 'user',
                    to: member.agentId,
                    toDisplay: member.agentId,
                    body: text.trim(),
                    timestamp: Date.now()
                });
                if (member.status === 'error') {
                    member.status = 'idle';
                    member.lastError = null;
                }
                group.running = true;
                pushMailLog(group, 'пользователь', member.agentId, text.trim());
                group.updatedAt = Date.now();
                return { ok: true, group };
            });
            if (res.ok) scheduleReadyDeliveries(res.group);
            sendResponse(res);
            return;
        }

        if (request.action === 'MEMBER_FINISHED_TURN') {
            const { groupId, agentId, messageKey, text, forced } = request;
            if (!text || !text.trim()) {
                sendResponse({ ok: false, error: 'Пустой текст ответа.' });
                return;
            }

            const outcome = await enqueueStorageUpdate((state) => {
                const group = state.groups[groupId];
                if (!group) return { ok: false, error: 'Группа не найдена.' };
                if (!group.running) return { ok: false, error: 'Группа на паузе.' };

                const senderMember = group.members.find((m) => m.agentId === agentId);
                if (!senderMember) return { ok: false, error: 'Участник не найден.' };

                if (!forced && senderMember.status !== 'busy') {
                    return { ok: false, error: `Ход от ${agentId} проигнорирован (статус: ${senderMember.status}).` };
                }

                const dedupeKey = `${senderMember.turnSeq || 0}:${messageKey}`;
                if (!forced && senderMember.lastForwardedKey === dedupeKey) {
                    return { ok: false, error: 'Дубликат ответа проигнорирован.' };
                }

                const parsed = parseOutgoingMails(text, senderMember, group);

                senderMember.status = 'idle';
                senderMember.pendingInputNonce = null;
                senderMember.pendingDelivery = null;
                senderMember.lastForwardedKey = dedupeKey;
                senderMember.lastError = null;
                group.round = (group.round || 0) + 1;

                const deliveredTargets = [];
                for (const mail of parsed.mails) {
                    const recipient = group.members.find((m) => m.agentId === mail.to);
                    if (!recipient) continue;
                    recipient.inbox.push({
                        id: `mail_${Date.now()}_${Math.random().toString(36).slice(2, 6)}`,
                        from: senderMember.agentId,
                        fromRole: senderMember.role,
                        to: recipient.agentId,
                        toDisplay: mail.toDisplay,
                        body: mail.body,
                        timestamp: Date.now()
                    });
                    deliveredTargets.push(recipient.agentId);
                }

                if (deliveredTargets.length > 0) {
                    senderMember.consecutiveBounces = 0;
                    const uniqueTargets = Array.from(new Set(deliveredTargets));
                    const logTo = uniqueTargets.join(', ') + (parsed.usedExecutorFallback ? ' (auto)' : '');
                    const logBody = parsed.mails.length === 1
                        ? parsed.mails[0].body
                        : parsed.mails.map((m) => `[-> ${m.to}] ${m.body}`).join('\n');
                    pushMailLog(group, senderMember.agentId, logTo, logBody);
                    group.lastNotice = null;
                }

                if (parsed.unknownRecipients.length > 0) {
                    const unknownList = parsed.unknownRecipients.join(', ');
                    senderMember.lastError = `Неизвестный адресат [MAIL]: ${unknownList}`;

                    const validOtherIds = group.members
                        .filter((m) => m.agentId !== senderMember.agentId)
                        .map((m) => `${m.agentId} (${m.role})`);
                    if ((senderMember.consecutiveBounces || 0) < 2 && validOtherIds.length > 0) {
                        senderMember.consecutiveBounces = (senderMember.consecutiveBounces || 0) + 1;
                        senderMember.inbox.push({
                            id: `mail_${Date.now()}_${Math.random().toString(36).slice(2, 6)}`,
                            from: 'system',
                            fromRole: 'system',
                            to: senderMember.agentId,
                            toDisplay: senderMember.agentId,
                            body: `Ошибка доставки: адресат(ы) [${unknownList}] не найдены в группе. Доступные участники: ${validOtherIds.join(', ')}. Повторите отправку с корректным ID в [MAIL to="..."].`,
                            timestamp: Date.now()
                        });
                    }
                } else if (parsed.matchedTagCount > 0 && parsed.mails.length === 0) {
                    group.lastNotice = `Агент "${senderMember.agentId}" адресовал [MAIL] только себе или несуществующей роли.`;
                } else if (parsed.mails.length === 0 && !parsed.hasDoneOrWaitTag && senderMember.role === 'decider') {
                    const othersWorking = group.members.some(
                        (m) => m.agentId !== senderMember.agentId && (m.status === 'busy' || m.status === 'sending' || m.inbox.length > 0)
                    );
                    if (!othersWorking) {
                        group.lastNotice = `Агент "${senderMember.agentId}" (решения) завершил ответ без блоков [MAIL to="..."].`;
                    }
                } else if (parsed.hasDoneOrWaitTag && parsed.mails.length === 0) {
                    group.lastNotice = `Агент "${senderMember.agentId}" передал сигнал [DONE]/[WAIT].`;
                }

                group.updatedAt = Date.now();
                return { ok: true, group };
            });

            if (!outcome.ok) {
                sendResponse(outcome);
                return;
            }

            scheduleReadyDeliveries(outcome.group);
            sendResponse({ ok: true });
            return;
        }

        sendResponse({ ok: false, error: `Неизвестная команда: ${request.action}` });
    })().catch((err) => {
        console.error('[Arena Bridge BG] Ошибка:', err);
        sendResponse({ ok: false, error: err?.message || String(err) });
    });

    return true;
});
