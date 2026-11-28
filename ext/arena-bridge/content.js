// Контент-скрипт для Arena Tab Bridge (Цикл 2 вкладок + Групповая почта)
// Поддерживает arena.ai /c/ и /agent/

(() => {
    const INSTANCE_KEY = '__arenaBridgeInstance';
    const existing = window[INSTANCE_KEY];

    if (existing) {
        let alive = false;
        try {
            alive = Boolean(existing.isAlive && existing.isAlive());
        } catch (_) {
            alive = false;
        }
        if (alive) {
            return;
        }
        try {
            existing.destroy();
        } catch (_) {}
    }

    let destroyed = false;
    let cachedTabId = null;
    let tabIdPromise = null;

    let refreshRunning = false;
    let refreshQueued = false;
    let injectQueue = Promise.resolve();

    let binding = null;

    let turnKey = null;
    let baseline = null;         // { key, count, text, wasIncomplete }
    let candidate = null;        // { key, text, stableSince }
    let submittedTurnKey = null;
    let isInjecting = false;
    let completedInputNonce = null;

    let pollTimer = null;
    let observer = null;
    let observerDebounceTimer = null;

    function isContextValid() {
        if (destroyed) return false;
        try {
            return Boolean(chrome.runtime && chrome.runtime.id);
        } catch (_) {
            return false;
        }
    }

    function sleep(ms) {
        return new Promise((resolve) => setTimeout(resolve, ms));
    }

    async function getMyTabId() {
        if (cachedTabId !== null) return cachedTabId;
        if (tabIdPromise) return tabIdPromise;

        tabIdPromise = (async () => {
            try {
                const res = await chrome.runtime.sendMessage({ action: 'GET_MY_TAB_ID' });
                if (res && res.tabId) {
                    cachedTabId = res.tabId;
                    return cachedTabId;
                }
            } catch (_) {
            } finally {
                tabIdPromise = null;
            }
            return null;
        })();

        return tabIdPromise;
    }

    function isElementVisible(el) {
        if (!el || !el.isConnected) return false;
        if (el.closest('[aria-hidden="true"], [inert], [data-sidebar="sidebar"]')) {
            return false;
        }
        if (typeof el.checkVisibility === 'function') {
            return el.checkVisibility({ checkOpacity: false, checkVisibilityCSS: true });
        }
        if (el.getClientRects().length === 0) return false;
        const style = window.getComputedStyle(el);
        return style.display !== 'none' && style.visibility !== 'hidden';
    }

    function getCleanText(el) {
        if (!el) return '';
        const buttons = Array.from(el.querySelectorAll('button'));
        if (buttons.length === 0) {
            return (el.innerText || el.textContent || '').trim();
        }
        const saved = buttons.map((b) => [b, b.style.display]);
        for (const [b] of saved) b.style.display = 'none';
        const text = (el.innerText || el.textContent || '').trim();
        for (const [b, prev] of saved) b.style.display = prev;
        return text;
    }

    function combineProseBlocks(proseBlocks) {
        if (!proseBlocks || proseBlocks.length === 0) return '';
        const texts = proseBlocks.map(getCleanText).filter(Boolean);
        if (texts.length === 0) return '';
        return texts.join('\n\n');
    }

    // -------------------------------------------------------------------------
    // Извлечение ответа и подсчёт сообщений (/agent/ и /c/)
    // -------------------------------------------------------------------------

    function countUserMessages() {
        let count = 0;

        const agentTranscripts = Array.from(
            document.querySelectorAll('div[data-perf-target="transcript"] [role="log"]')
        ).filter(isElementVisible);
        if (agentTranscripts.length > 0) {
            count += Array.from(
                agentTranscripts[0].querySelectorAll('[data-user-message-layout="true"]')
            ).filter(isElementVisible).length;
        }

        const chatTranscripts = Array.from(
            document.querySelectorAll('ol[data-perf-target="transcript"]')
        ).filter(isElementVisible);
        if (chatTranscripts.length > 0) {
            count += Array.from(chatTranscripts[0].children).filter(
                (row) => isElementVisible(row) && (row.classList.contains('justify-end') || Boolean(row.querySelector('.bg-surface-raised')))
            ).length;
        }

        return count;
    }

    function extractAgentMessage() {
        const transcripts = Array.from(
            document.querySelectorAll('div[data-perf-target="transcript"] [role="log"]')
        ).filter(isElementVisible);

        const scope = transcripts[0] || document;
        const allMsgEls = Array.from(
            scope.querySelectorAll('[data-agent-transcript-message="true"]')
        ).filter(isElementVisible);

        const assistantMsgs = allMsgEls.filter(
            (el) => !el.querySelector('[data-user-message-layout="true"]')
        );
        if (assistantMsgs.length === 0) return null;

        const msgEl = assistantMsgs[assistantMsgs.length - 1];
        const msgId =
            msgEl.getAttribute('data-chat-message-id') ||
            msgEl.id ||
            `agent_${assistantMsgs.length}`;

        const proseBlocks = Array.from(msgEl.querySelectorAll('.prose')).filter((p) => {
            if (p.classList.contains('prose-sm')) return false;
            if (p.parentElement && p.parentElement.closest('.prose')) return false;
            if (p.closest('[data-state], section[id^="rubric-"], [data-user-message-layout="true"], button')) {
                return false;
            }
            return getCleanText(p).length > 0;
        });

        const text = combineProseBlocks(proseBlocks);

        const hasReviewPanel = Boolean(
            Array.from(document.querySelectorAll('button[aria-label="Close review panel"]')).find(isElementVisible)
        );
        const hasCompletionFooter = Boolean(
            msgEl.querySelector('time[datetime]') ||
            msgEl.querySelector('button[aria-label="Copy"]') ||
            hasReviewPanel
        );

        return {
            mode: 'agent',
            key: `agent:${msgId}`,
            count: assistantMsgs.length,
            text,
            hasCompletionFooter,
            containerEl: msgEl
        };
    }

    function extractChatMessage() {
        const transcripts = Array.from(
            document.querySelectorAll('ol[data-perf-target="transcript"]')
        ).filter(isElementVisible);

        if (transcripts.length === 0) return null;
        const ol = transcripts[0];

        const assistantRows = Array.from(ol.children).filter((row) => {
            if (!isElementVisible(row)) return false;
            if (
                row.classList.contains('justify-end') &&
                !row.querySelector('button[aria-label="Like this response"]')
            ) {
                return false;
            }
            return (
                Boolean(row.querySelector('button[aria-label="Like this response"], button[aria-label="Dislike this response"]')) ||
                Array.from(row.querySelectorAll('h2')).some((h) => h.textContent.includes('Message from')) ||
                Array.from(row.querySelectorAll('.prose')).some((p) => !p.closest('.bg-surface-raised'))
            );
        });

        if (assistantRows.length === 0) return null;

        const isReversed = window.getComputedStyle(ol).flexDirection === 'column-reverse';
        const row = isReversed ? assistantRows[0] : assistantRows[assistantRows.length - 1];

        const card =
            Array.from(row.querySelectorAll('.bg-surface-primary')).find(isElementVisible) || row;

        const proseBlocks = Array.from(card.querySelectorAll('.prose')).filter((p) => {
            if (p.classList.contains('prose-sm')) return false;
            if (p.parentElement && p.parentElement.closest('.prose')) return false;
            if (p.closest('[data-state], .bg-surface-raised, button')) {
                return false;
            }
            return getCleanText(p).length > 0;
        });

        const text = combineProseBlocks(proseBlocks);
        const hasCompletionFooter = Boolean(
            card.querySelector('button[aria-label="Like this response"], button[aria-label="Dislike this response"]')
        );

        return {
            mode: 'chat',
            key: `chat:${assistantRows.length}`,
            count: assistantRows.length,
            text,
            hasCompletionFooter,
            containerEl: card
        };
    }

    function extractLatestAssistantMessage() {
        return extractAgentMessage() || extractChatMessage();
    }

    // -------------------------------------------------------------------------
    // Поле ввода, кнопка остановки и отправка текста
    // -------------------------------------------------------------------------

    function isValidInputEl(el) {
        if (!isElementVisible(el)) return false;
        if (el.tagName === 'TEXTAREA' || el.tagName === 'INPUT') {
            if (el.classList.contains('g-recaptcha-response')) return false;
            if (el.getAttribute('tabindex') === '-1') return false;
            if (el.disabled) return false;
        }
        return true;
    }

    function findInputInContainer(container) {
        if (!container) return null;

        const tiptap = Array.from(
            container.querySelectorAll('.tiptap[contenteditable="true"], .ProseMirror[contenteditable="true"], [contenteditable="true"]')
        ).find(isValidInputEl);
        if (tiptap) return tiptap;

        const textarea = Array.from(
            container.querySelectorAll('textarea[name="message"], textarea')
        ).find(isValidInputEl);
        return textarea || null;
    }

    function findComposerAndInput() {
        const containerCandidates = [];

        for (const el of document.querySelectorAll('[data-perf-target="composer"]')) {
            if (isElementVisible(el)) containerCandidates.push(el);
        }
        for (const editorWrap of document.querySelectorAll('.editor-content')) {
            if (!isElementVisible(editorWrap)) continue;
            const c = editorWrap.closest('.bg-surface-secondary') || editorWrap.parentElement;
            if (c && !containerCandidates.includes(c)) containerCandidates.push(c);
        }
        for (const ta of document.querySelectorAll('textarea[name="message"]')) {
            if (!isValidInputEl(ta)) continue;
            const c = ta.closest('form') || ta.closest('.bg-surface-secondary') || ta.parentElement;
            if (c && !containerCandidates.includes(c)) containerCandidates.push(c);
        }

        for (const composer of containerCandidates) {
            const inputEl = findInputInContainer(composer);
            if (inputEl) {
                return { composer, inputEl };
            }
        }

        // Глобальный запасной поиск, если структура обёртки изменилась
        const globalInput = Array.from(
            document.querySelectorAll('.tiptap[contenteditable="true"], .ProseMirror[contenteditable="true"], [contenteditable="true"], textarea[name="message"], textarea')
        ).find(isValidInputEl);

        if (globalInput) {
            const composer =
                globalInput.closest('[data-perf-target="composer"]') ||
                globalInput.closest('form') ||
                globalInput.closest('.bg-surface-secondary') ||
                globalInput.parentElement;
            return { composer, inputEl: globalInput };
        }

        return null;
    }

    function findVisibleComposerContainer() {
        const found = findComposerAndInput();
        if (found?.composer) return found.composer;

        const composers = Array.from(
            document.querySelectorAll('[data-perf-target="composer"]')
        ).filter(isElementVisible);
        if (composers.length > 0) return composers[0];

        const editorWrap = Array.from(document.querySelectorAll('.editor-content')).find(isElementVisible);
        if (editorWrap) {
            return editorWrap.closest('.bg-surface-secondary') || editorWrap.parentElement;
        }
        return null;
    }

    function collectInputDiagnostics() {
        const path = window.location.pathname;
        const hiddenState = document.hidden ? 'hidden' : 'visible';
        const composers = document.querySelectorAll('[data-perf-target="composer"]').length;
        const editors = document.querySelectorAll('.editor-content').length;
        const ce = document.querySelectorAll('.tiptap, .ProseMirror, [contenteditable="true"]').length;
        const tas = Array.from(document.querySelectorAll('textarea')).filter(
            (t) => !t.classList.contains('g-recaptcha-response') && t.getAttribute('tabindex') !== '-1'
        ).length;
        return `url=${path}, tab=${hiddenState}, composers=${composers}, editors=${editors}, contenteditable=${ce}, textareas=${tas}`;
    }

    function findSendButton(composer) {
        const searchRoot = composer || document;
        const candidates = Array.from(
            searchRoot.querySelectorAll(
                'button[data-perf-target="send"], button[aria-label="Send message"], button[aria-label*="Send" i], button[type="submit"]'
            )
        ).filter(isElementVisible);
        return candidates[0] || null;
    }

    function getInputTextLength(inputEl) {
        if (!inputEl || !inputEl.isConnected) return 0;
        if (inputEl.tagName === 'TEXTAREA' || inputEl.tagName === 'INPUT') {
            return (inputEl.value || '').trim().length;
        }
        return getCleanText(inputEl).length;
    }

    function isPageGenerating(msgContainer, hasCompletionFooter) {
        const composer = findVisibleComposerContainer();
        if (composer) {
            const buttons = Array.from(composer.querySelectorAll('button')).filter(isElementVisible);
            for (const btn of buttons) {
                const label = (btn.getAttribute('aria-label') || '').toLowerCase();
                const txt = (btn.innerText || btn.textContent || '').trim().toLowerCase();
                const target = (btn.getAttribute('data-perf-target') || '').toLowerCase();
                if (
                    target === 'stop' ||
                    /\b(stop|cancel|abort|остановить|прервать)\b/i.test(label) ||
                    /\b(stop|cancel|остановить|прервать)\b/i.test(txt)
                ) {
                    return true;
                }
            }
        }

        const mainStopBtns = Array.from(
            document.querySelectorAll('main button[data-perf-target="stop"], main button[aria-label*="Stop" i]')
        ).filter(isElementVisible);
        if (mainStopBtns.length > 0) return true;

        if (!hasCompletionFooter && msgContainer && msgContainer.querySelector('.animate-spin, .animate-pulse')) {
            return true;
        }

        return false;
    }

    function clickElementReliably(el) {
        if (!el) return;
        try {
            el.dispatchEvent(new PointerEvent('pointerdown', { bubbles: true, cancelable: true }));
            el.dispatchEvent(new MouseEvent('mousedown', { bubbles: true, cancelable: true }));
            el.dispatchEvent(new PointerEvent('pointerup', { bubbles: true, cancelable: true }));
            el.dispatchEvent(new MouseEvent('mouseup', { bubbles: true, cancelable: true }));
            el.click();
        } catch (_) {}
    }

    function pressEnterOnInput(inputEl) {
        if (!inputEl || !inputEl.isConnected) return;
        try {
            inputEl.focus();
            for (const type of ['keydown', 'keypress', 'keyup']) {
                inputEl.dispatchEvent(new KeyboardEvent(type, {
                    key: 'Enter',
                    code: 'Enter',
                    keyCode: 13,
                    which: 13,
                    bubbles: true,
                    cancelable: true
                }));
            }
        } catch (_) {}
    }

    async function dismissAgentReviewPanelIfBlocking(useCloseFallback = false) {
        const closeButtons = Array.from(
            document.querySelectorAll('button[aria-label="Close review panel"]')
        ).filter(isElementVisible);

        if (closeButtons.length === 0) return false;

        const closeBtn = closeButtons[0];
        const panel = closeBtn.closest('[tabindex="-1"]') || closeBtn.parentElement?.parentElement;

        if (!useCloseFallback && panel) {
            const panelBtns = Array.from(panel.querySelectorAll('button')).filter(isElementVisible);
            const continueBtn = panelBtns.find((btn) => {
                const txt = (btn.innerText || btn.textContent || '').toLowerCase();
                return txt.includes('продолжить') || txt.includes('continue');
            });
            if (continueBtn) {
                clickElementReliably(continueBtn);
                return true;
            }
        }

        clickElementReliably(closeBtn);
        document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', code: 'Escape', keyCode: 27, bubbles: true }));
        return true;
    }

    async function waitForComposerAndInput(timeoutMs = 12000) {
        const startedAt = Date.now();
        const deadline = startedAt + timeoutMs;
        let clickedContinue = false;
        let clickedCloseFallback = false;

        while (Date.now() < deadline && isContextValid()) {
            const found = findComposerAndInput();
            if (found) return found;

            if (!clickedContinue) {
                clickedContinue = await dismissAgentReviewPanelIfBlocking(false);
            } else if (!clickedCloseFallback && Date.now() - startedAt > 2500) {
                clickedCloseFallback = await dismissAgentReviewPanelIfBlocking(true);
            }

            await sleep(200);
        }

        return null;
    }

    function setTextareaValueReact(textarea, text) {
        textarea.focus();
        textarea.dispatchEvent(new Event('focus', { bubbles: true }));
        const tracker = textarea._valueTracker;
        if (tracker && text !== '') {
            try {
                tracker.setValue('');
            } catch (_) {}
        }
        const proto =
            textarea instanceof HTMLTextAreaElement
                ? HTMLTextAreaElement.prototype
                : HTMLInputElement.prototype;
        const descriptor = Object.getOwnPropertyDescriptor(proto, 'value');
        if (descriptor && typeof descriptor.set === 'function') {
            descriptor.set.call(textarea, text);
        } else {
            textarea.value = text;
        }
        textarea.dispatchEvent(new InputEvent('input', { bubbles: true, inputType: 'insertText', data: text }));
        textarea.dispatchEvent(new Event('change', { bubbles: true }));
    }

    function textMatchesInserted(editorEl, expectedText) {
        const current = getCleanText(editorEl);
        if (!current) return false;
        const probe = expectedText.trim().split(/\s+/)[0] || '';
        return probe ? current.includes(probe) : current.length > 0;
    }

    async function setContentEditableText(editorEl, text) {
        editorEl.focus();
        editorEl.dispatchEvent(new Event('focus', { bubbles: true }));

        if (getCleanText(editorEl).length > 0) {
            try {
                document.execCommand('selectAll', false, null);
                document.execCommand('delete', false, null);
            } catch (_) {}
            if (getCleanText(editorEl).length > 0) {
                editorEl.replaceChildren(document.createElement('p'));
                editorEl.dispatchEvent(new InputEvent('input', { bubbles: true }));
            }
        }

        try {
            const selection = window.getSelection();
            const range = document.createRange();
            range.selectNodeContents(editorEl);
            selection.removeAllRanges();
            selection.addRange(range);
        } catch (_) {}

        await sleep(50);

        let inserted = false;
        try {
            const dt = new DataTransfer();
            dt.setData('text/plain', text);
            const pasteEvt = new ClipboardEvent('paste', {
                clipboardData: dt,
                bubbles: true,
                cancelable: true
            });
            editorEl.dispatchEvent(pasteEvt);
            await sleep(50);
            inserted = textMatchesInserted(editorEl, text);
        } catch (_) {}

        if (!inserted) {
            try {
                document.execCommand('selectAll', false, null);
                document.execCommand('insertText', false, text);
                await sleep(50);
                inserted = textMatchesInserted(editorEl, text);
            } catch (_) {}
        }

        if (!inserted) {
            const lines = text.split(/\r?\n/);
            const paragraphs = lines.map((line) => {
                const p = document.createElement('p');
                if (line) {
                    p.textContent = line;
                } else {
                    p.appendChild(document.createElement('br'));
                }
                return p;
            });
            editorEl.replaceChildren(...paragraphs);
            editorEl.dispatchEvent(new InputEvent('input', { bubbles: true, inputType: 'insertText', data: text }));
            await sleep(100);
        }
    }

    async function waitForSubmissionConfirmation(inputEl, initialHref, initialUserMsgs, timeoutMs = 2500) {
        const deadline = Date.now() + timeoutMs;
        while (Date.now() < deadline && isContextValid()) {
            if (
                !inputEl.isConnected ||
                window.location.href !== initialHref ||
                getInputTextLength(inputEl) === 0 ||
                isPageGenerating(null, false) ||
                countUserMessages() > initialUserMsgs
            ) {
                return true;
            }
            await sleep(150);
        }
        return false;
    }

    async function injectAndSend(text, onHydratedBeforeSend) {
        if (!text || !text.trim()) {
            return { ok: false, error: 'Нельзя отправить пустой текст.' };
        }

        const found = await waitForComposerAndInput(12000);
        if (!found) {
            return {
                ok: false,
                error: `Поле ввода чата не найдено на странице (${collectInputDiagnostics()}).`
            };
        }

        if (typeof onHydratedBeforeSend === 'function') {
            onHydratedBeforeSend();
        }

        const { composer, inputEl } = found;
        const initialHref = window.location.href;
        const initialUserMsgs = countUserMessages();

        if (inputEl.tagName === 'TEXTAREA' || inputEl.tagName === 'INPUT') {
            setTextareaValueReact(inputEl, text);
        } else {
            await setContentEditableText(inputEl, text);
        }

        const deadline = Date.now() + 3000;
        let sendBtn = null;
        while (Date.now() < deadline && isContextValid()) {
            sendBtn = findSendButton(composer);
            if (sendBtn && !sendBtn.disabled) {
                break;
            }
            await sleep(100);
        }

        if (sendBtn && sendBtn.disabled) {
            return { ok: false, error: 'Кнопка отправки осталась неактивной после вставки текста.' };
        }

        if (sendBtn) {
            clickElementReliably(sendBtn);
            const confirmed = await waitForSubmissionConfirmation(inputEl, initialHref, initialUserMsgs, 2500);
            if (confirmed) return { ok: true };

            pressEnterOnInput(inputEl);
            const confirmedByEnter = await waitForSubmissionConfirmation(inputEl, initialHref, initialUserMsgs, 1500);
            if (confirmedByEnter) return { ok: true };

            return {
                ok: false,
                error: 'Текст вставлен, но отправка не подтвердилась (поле не очистилось и генерация не началась).'
            };
        }

        const form = inputEl.closest('form');
        if (form) {
            try {
                form.requestSubmit();
                const confirmed = await waitForSubmissionConfirmation(inputEl, initialHref, initialUserMsgs, 2500);
                if (confirmed) return { ok: true };
            } catch (_) {}
        }

        return { ok: false, error: 'Кнопка отправки не найдена на странице.' };
    }

    // -------------------------------------------------------------------------
    // Отслеживание ходов и завершения ответа
    // -------------------------------------------------------------------------

    function buildTurnKeyFromRequest(req) {
        if (req.mode === 'pair' && req.pairId && req.role && req.turnSeq !== undefined) {
            return `pair:${req.pairId}:${req.role}:${req.turnSeq}`;
        }
        if (req.mode === 'group' && req.groupId && req.agentId && req.turnSeq !== undefined) {
            return `group:${req.groupId}:${req.agentId}:${req.turnSeq}`;
        }
        return null;
    }

    function getCurrentTurnDescriptor(b) {
        if (!b) return null;
        if (b.mode === 'pair') {
            return {
                key: `pair:${b.pair.id}:${b.role}:${b.pair.turnSeq || 0}`,
                pendingNonce: b.pair.pendingInputNonce
            };
        }
        return {
            key: `group:${b.group.id}:${b.member.agentId}:${b.member.turnSeq || 0}`,
            pendingNonce: b.member.pendingInputNonce
        };
    }

    function captureBaseline() {
        const latest = extractLatestAssistantMessage();
        if (!latest) {
            baseline = null;
            return;
        }
        baseline = {
            key: latest.key,
            count: latest.count,
            text: latest.text,
            wasIncomplete: !latest.hasCompletionFooter || isPageGenerating(latest.containerEl, latest.hasCompletionFooter)
        };
    }

    function resetTurnTracking(b) {
        const desc = getCurrentTurnDescriptor(b);
        if (!desc || turnKey === desc.key) return;
        turnKey = desc.key;
        candidate = null;
        captureBaseline();
    }

    function clearTurnTracking() {
        turnKey = null;
        baseline = null;
        candidate = null;
    }

    async function submitCompletedTurn(b, latest, forced = false) {
        const desc = getCurrentTurnDescriptor(b);
        if (!desc) return;
        if (!forced && submittedTurnKey === desc.key) return;
        submittedTurnKey = desc.key;
        candidate = null;

        try {
            let res;
            if (b.mode === 'pair') {
                res = await chrome.runtime.sendMessage({
                    action: 'PAIR_FINISHED_TURN',
                    pairId: b.pair.id,
                    role: b.role,
                    messageKey: latest.key,
                    text: latest.text,
                    forced
                });
            } else {
                res = await chrome.runtime.sendMessage({
                    action: 'MEMBER_FINISHED_TURN',
                    groupId: b.group.id,
                    agentId: b.member.agentId,
                    messageKey: latest.key,
                    text: latest.text,
                    forced
                });
            }
            if (res && res.ok === false) {
                console.warn('[Arena Bridge] Фоновый скрипт отклонил ход:', res.error);
            }
        } catch (err) {
            console.error('[Arena Bridge] Не удалось отправить результат фоновому скрипту:', err);
            submittedTurnKey = null;
        }
    }

    function evaluateTurn() {
        if (!isContextValid() || destroyed) return;
        if (!binding) return;
        if (isInjecting) return;

        const desc = getCurrentTurnDescriptor(binding);
        if (!desc) return;
        if (desc.pendingNonce && desc.pendingNonce !== completedInputNonce) {
            return;
        }
        if (submittedTurnKey === desc.key) return;

        const latest = extractLatestAssistantMessage();
        if (!latest || !latest.text) return;

        if (isPageGenerating(latest.containerEl, latest.hasCompletionFooter)) {
            candidate = null;
            return;
        }

        const isNewSinceBaseline =
            !baseline ||
            latest.key !== baseline.key ||
            latest.count !== baseline.count ||
            latest.text !== baseline.text ||
            (baseline.wasIncomplete && latest.hasCompletionFooter);

        if (!isNewSinceBaseline) return;

        const now = Date.now();
        const requiredQuietMs = latest.hasCompletionFooter ? 1200 : 4000;

        if (!candidate || candidate.key !== latest.key || candidate.text !== latest.text) {
            candidate = {
                key: latest.key,
                text: latest.text,
                stableSince: now
            };
            return;
        }

        if (now - candidate.stableSince >= requiredQuietMs) {
            submitCompletedTurn(binding, latest, false);
        }
    }

    function startWatchers() {
        if (!pollTimer) {
            pollTimer = setInterval(evaluateTurn, 800);
        }
        if (!observer && document.body) {
            observer = new MutationObserver(() => {
                if (observerDebounceTimer) return;
                observerDebounceTimer = setTimeout(() => {
                    observerDebounceTimer = null;
                    evaluateTurn();
                }, 250);
            });
            observer.observe(document.body, {
                childList: true,
                subtree: true,
                characterData: true
            });
        }
    }

    function stopWatchers() {
        if (pollTimer) {
            clearInterval(pollTimer);
            pollTimer = null;
        }
        if (observer) {
            observer.disconnect();
            observer = null;
        }
        if (observerDebounceTimer) {
            clearTimeout(observerDebounceTimer);
            observerDebounceTimer = null;
        }
    }

    function applyState(activePairs, groups) {
        if (!cachedTabId) return;

        let nextBinding = null;

        for (const group of Object.values(groups || {})) {
            if (!group || !group.running) continue;
            const member = (group.members || []).find((m) => m.tabId === cachedTabId);
            if (member && (member.status === 'busy' || member.status === 'sending')) {
                nextBinding = { mode: 'group', group, member };
                break;
            }
        }

        if (!nextBinding) {
            for (const pair of Object.values(activePairs || {})) {
                if (!pair || !pair.running) continue;
                let role = null;
                if (pair.tabA === cachedTabId) role = 'A';
                else if (pair.tabB === cachedTabId) role = 'B';
                if (role && pair.turn === role) {
                    nextBinding = { mode: 'pair', pair, role };
                    break;
                }
            }
        }

        binding = nextBinding;

        if (binding) {
            resetTurnTracking(binding);
            startWatchers();
            evaluateTurn();
        } else {
            clearTurnTracking();
            stopWatchers();
        }
    }

    async function refreshStateFromStorage() {
        if (!isContextValid()) return;
        if (refreshRunning) {
            refreshQueued = true;
            return;
        }
        refreshRunning = true;

        try {
            do {
                refreshQueued = false;
                const tabId = await getMyTabId();
                if (tabId === null || !isContextValid()) return;
                const data = await chrome.storage.local.get(['activePairs', 'groups']);
                if (!isContextValid()) return;
                applyState(data.activePairs || {}, data.groups || {});
            } while (refreshQueued && isContextValid());
        } finally {
            refreshRunning = false;
        }
    }

    // -------------------------------------------------------------------------
    // Обработчики событий
    // -------------------------------------------------------------------------

    function onStorageChanged(changes, areaName) {
        if (areaName !== 'local') return;
        if (!changes.activePairs && !changes.groups) return;
        if (!isContextValid()) return;
        refreshStateFromStorage();
    }

    function onRuntimeMessage(request, sender, sendResponse) {
        if (!isContextValid()) return;

        if (request.action === 'PING') {
            getMyTabId().then((id) => sendResponse({ ok: true, tabId: id }));
            return true;
        }

        if (request.action === 'SYNC_STATE') {
            refreshStateFromStorage().then(() => sendResponse({ ok: true }));
            return true;
        }

        if (request.action === 'INPUT_AND_SEND') {
            injectQueue = injectQueue.then(async () => {
                isInjecting = true;
                candidate = null;
                submittedTurnKey = null;

                const explicitTurnKey = buildTurnKeyFromRequest(request);
                if (explicitTurnKey) {
                    turnKey = explicitTurnKey;
                }

                try {
                    const result = await injectAndSend(request.text, () => {
                        captureBaseline();
                    });
                    if (result.ok) {
                        completedInputNonce = request.nonce || null;
                    }
                    sendResponse(result);
                } catch (err) {
                    sendResponse({ ok: false, error: err?.message || String(err) });
                } finally {
                    isInjecting = false;
                    await refreshStateFromStorage();
                }
            });
            return true;
        }

        if (request.action === 'TRIGGER_CHECK') {
            (async () => {
                await refreshStateFromStorage();

                let targetBinding = binding;
                if (!targetBinding && request.mode === 'group') {
                    const data = await chrome.storage.local.get(['groups']);
                    const g = (data.groups || {})[request.groupId];
                    const m = g?.members?.find((x) => x.agentId === request.agentId);
                    if (g && m) targetBinding = { mode: 'group', group: g, member: m };
                } else if (!targetBinding && request.mode === 'pair') {
                    const data = await chrome.storage.local.get(['activePairs']);
                    const p = (data.activePairs || {})[request.pairId];
                    if (p) targetBinding = { mode: 'pair', pair: p, role: request.role };
                }

                if (!targetBinding) {
                    sendResponse({ ok: false, error: 'Эта вкладка не состоит в активной паре или группе.' });
                    return;
                }

                const latest = extractLatestAssistantMessage();
                if (!latest || !latest.text) {
                    sendResponse({ ok: false, error: 'На странице не найден ответ модели.' });
                    return;
                }
                if (isPageGenerating(latest.containerEl, latest.hasCompletionFooter)) {
                    sendResponse({ ok: false, error: 'Модель ещё генерирует ответ.' });
                    return;
                }

                await submitCompletedTurn(targetBinding, latest, true);
                sendResponse({ ok: true });
            })();
            return true;
        }
    }

    chrome.storage.onChanged.addListener(onStorageChanged);
    chrome.runtime.onMessage.addListener(onRuntimeMessage);

    window[INSTANCE_KEY] = {
        isAlive: isContextValid,
        destroy: () => {
            destroyed = true;
            stopWatchers();
            try {
                chrome.storage.onChanged.removeListener(onStorageChanged);
                chrome.runtime.onMessage.removeListener(onRuntimeMessage);
            } catch (_) {}
        }
    };

    refreshStateFromStorage();
})();
