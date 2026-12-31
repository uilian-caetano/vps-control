/* Refresh authenticated status using GET only. Never repeat a mutation or erase a form. */
(() => {
    const selector = '[data-live-panel]';
    let edited = false;
    let submitting = false;
    const markEdited = event => { if (event.target.closest(selector)) edited = true; };
    document.addEventListener('input', markEdited);
    document.addEventListener('change', markEdited);
    document.addEventListener('submit', event => { if (event.target.closest(selector)) submitting = true; });
    function delay(panel) {
        return panel.querySelector('[data-live-pending="1"]') ? 5000 : 30000;
    }
    function schedule() {
        const panel = document.querySelector(selector);
        if (panel && !submitting) setTimeout(refresh, delay(panel));
    }
    async function refresh() {
        const panel = document.querySelector(selector);
        if (!panel || submitting) return;
        if (document.visibilityState !== 'visible' || edited || panel.querySelector('details[open]') || panel.contains(document.activeElement)) { schedule(); return; }
        const controller = new AbortController();
        const timeout = setTimeout(() => controller.abort(), 8000);
        try {
            const response = await fetch(location.pathname + location.search, {
                method: 'GET', credentials: 'same-origin', redirect: 'manual', cache: 'no-store', signal: controller.signal
            });
            if (response.type === 'opaqueredirect') return;
            if (!response.ok || response.headers.get('X-Sites-Panel') !== panel.dataset.livePanel) throw Error('status');
            const page = new DOMParser().parseFromString(await response.text(), 'text/html');
            const fresh = page.querySelector(selector);
            if (!fresh || fresh.dataset.livePanel !== panel.dataset.livePanel) throw Error('status');
            if (!edited && !submitting && !panel.querySelector('details[open]') && !panel.contains(document.activeElement)) {
                panel.replaceWith(document.importNode(fresh, true));
                const footer = document.querySelector('main > footer');
                const nextFooter = page.querySelector('main > footer');
                if (footer && nextFooter) footer.textContent = nextFooter.textContent;
            }
        } catch {
            const notice = panel.querySelector('[data-live-notice]');
            if (notice) notice.textContent = 'Status temporariamente indisponível. Nova consulta automática em instantes.';
        } finally { clearTimeout(timeout); }
        schedule();
    }
    schedule();
})();
