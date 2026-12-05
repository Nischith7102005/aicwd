/**
 * Monitr.ai — dashboard A/B experiment tagging (GA4: G-FK3PF0KZ2R)
 *
 * The experiment compares two versions of the dashboard:
 *
 *   A_control   → the dashboard as shipped today (no design change)
 *   B_redesign  → the redesigned dashboard (clearer grouping + navigation)
 *
 * GA4 cannot split traffic by itself (Google Optimize was shut down in 2023),
 * so this file does the two jobs GA4 expects an experiment to do:
 *
 *   1. decide which version the visitor is seeing and stick to it;
 *   2. tell GA4 which version that is — as the user property
 *      `dashboard_version` (so every later event carries it) and as a
 *      one-off `experiment_impression` event (so exposure is measurable).
 *
 * It also records whether the dashboard is actually *usable*: time to load,
 * first meaningful interaction, a deep-workflow flag (two different kinds of
 * interaction in one visit), and script errors. Those are the metrics that
 * separate "looks nicer" from "easier to navigate and work with".
 *
 * ── Two ways to run it ─────────────────────────────────────────────────────
 *
 * MODE = 'page'  (default) PRE/POST design — recommended for this project.
 *                While the old dashboard is live, every dashboard page visit is
 *                tagged A_control. On launch day you change ONE constant,
 *                CURRENT_VERSION, to 'B_redesign' (and deploy the redesign);
 *                everything after that is tagged B_redesign. Nothing is random
 *                and nothing is mislabelled, so the report compares the old
 *                design's period with the new design's period.
 *                A redesign served from its own file (dashboard-v2.html,
 *                dashboard-new.html, dashboard-b.html) is tagged automatically
 *                by PAGE_MAP without touching the constant.
 *
 * MODE = 'split' CONCURRENT A/B — random 50/50, assignment remembered in
 *                localStorage. Only switch to this when BOTH designs are
 *                actually served from the same URL (i.e. your server or a
 *                client-side router picks the version BEFORE this file runs).
 *                ab.js only *labels* traffic; it does not serve variants.
 *
 * A `?v=a` / `?v=b` query parameter overrides the label for QA. Never analyse
 * traffic that carries that parameter — it is not a random sample.
 *
 * Register in GA4 Admin → Data display → Custom definitions before launch:
 *   user property  dashboard_version   (User scope)
 *   event param    experiment_name     (Event scope)
 *   event param    experiment_variant  (Event scope)
 *   event param    element_kind        (Event scope)
 *   event param    error_type          (Event scope)
 *   event param    load_ms             (Event scope, metric — Integer)
 */
(function () {
    'use strict';

    var EXPERIMENT = 'dashboard_redesign';
    var STORE_KEY = 'monitr_ab_' + EXPERIMENT;
    var SEEN_KEY = STORE_KEY + '_impression';

    // 'page' = pre/post design (flip CURRENT_VERSION on launch day).
    // 'split' = concurrent random A/B (needs server-side variant serving).
    var MODE = 'page';
    var SPLIT = 0.5;

    // ── LAUNCH DAY SWITCH ────────────────────────────────────────────────────
    // 'A_control'  while the current (unchanged) dashboard is live.
    // 'B_redesign' the moment the redesigned dashboard goes live.
    // Nothing else in this file needs to change.
    var CURRENT_VERSION = 'A_control';

    // Files that identify themselves as the redesign regardless of the switch.
    var PAGE_MAP = {
        'dashboard-v2': 'B_redesign',
        'dashboard-new': 'B_redesign',
        'dashboard-b': 'B_redesign',
    };

    function storageGet(key) {
        try { return window.localStorage.getItem(key); } catch (e) { return null; }
    }

    function storageSet(key, value) {
        try { window.localStorage.setItem(key, value); } catch (e) { /* private mode */ }
    }

    function pageKey() {
        var file = (window.location.pathname.split('/').pop() || '').replace(/\.html?$/i, '');
        return (file || 'index').toLowerCase();
    }

    function forcedVariant() {
        var params = new URLSearchParams(window.location.search);
        var raw = (params.get('v') || params.get('variant') || '').toLowerCase();
        if (raw === 'a' || raw === 'control' || raw === 'a_control') return 'A_control';
        if (raw === 'b' || raw === 'redesign' || raw === 'b_redesign') return 'B_redesign';
        return null;
    }

    function assign() {
        var forced = forcedVariant();
        if (forced) return forced;

        if (MODE === 'split') {
            var saved = storageGet(STORE_KEY);
            if (saved === 'A_control' || saved === 'B_redesign') return saved;
            var pick = Math.random() < SPLIT ? 'A_control' : 'B_redesign';
            storageSet(STORE_KEY, pick);
            return pick;
        }

        var page = pageKey();
        if (PAGE_MAP[page]) return PAGE_MAP[page];
        // Any dashboard page that is not explicitly a redesign build is the
        // version named by CURRENT_VERSION. Other pages stay untagged.
        if (/^dashboard/.test(page)) return CURRENT_VERSION;
        return null;
    }

    var version = assign();

    // Pages outside the experiment (index, auth, key) are left untagged.
    if (!version) return;

    function track(name, params) {
        if (typeof window.trackEvent === 'function') window.trackEvent(name, params);
    }

    // Expose the assignment so the page's own events (e.g. dashboard_opened)
    // can include it as a parameter, and so QA can read it from the console.
    window.AB = {
        experiment: EXPERIMENT,
        version: version,
        mode: MODE,
        isVariantB: version === 'B_redesign',
    };

    // ── 1. User property: every later event inherits the version ──────────
    if (typeof window.trackUser === 'function') {
        window.trackUser({
            dashboard_version: version,
            experiment_name: EXPERIMENT,
        });
    }

    // ── 2. Exposure: one impression per browser per variant ───────────────
    if (storageGet(SEEN_KEY) !== version) {
        track('experiment_impression', {
            experiment_name: EXPERIMENT,
            experiment_variant: version,
            dashboard_version: version,
        });
        storageSet(SEEN_KEY, version);
    }

    // ── 3. Usability signals (no design changes required) ─────────────────
    // First occurrence of each kind of interaction, plus one "deep workflow"
    // event when a visitor uses two different kinds in the same visit. This
    // is what tells you whether the redesign is easier to navigate and work
    // with, not just nicer to look at.
    var kinds = {};
    var kindCount = 0;
    var deepFired = false;

    function classify(el) {
        if (!el || !el.matches) return null;
        if (el.matches('canvas')) return 'chart';
        if (el.matches('a[href]')) return 'nav';
        if (el.matches('select, input, [role="tab"], [role="switch"]')) return 'filter';
        if (el.matches('button, [role="button"], [onclick]')) return 'control';
        return null;
    }

    document.addEventListener('click', function (event) {
        var target = event.target;
        if (!target || !target.closest) return;
        var el = target.closest('canvas, a[href], button, [role="button"], [role="tab"], select, input, [onclick]');
        var kind = classify(el);
        if (!kind) return;

        if (!kinds[kind]) {
            kinds[kind] = true;
            kindCount += 1;
            track('dashboard_interaction', {
                element_kind: kind,
                dashboard_version: version,
                page: pageKey(),
            });
            if (kindCount >= 2 && !deepFired) {
                deepFired = true;
                track('dashboard_deep_workflow', {
                    dashboard_version: version,
                    page: pageKey(),
                });
            }
        }
    }, true);

    // ── 4. Time to load (dashboard is chart-heavy; this is a real cost) ───
    window.addEventListener('load', function () {
        setTimeout(function () {
            var start = window.performance && window.performance.timing
                ? window.performance.timing.navigationStart
                : 0;
            var ms = start ? Math.round(Date.now() - start) : 0;
            if (ms > 0) {
                track('dashboard_ready', {
                    load_ms: ms,
                    dashboard_version: version,
                });
            }
        }, 400);
    });

    // ── 5. Errors: a "better" design that breaks is not better ────────────
    window.addEventListener('error', function (event) {
        var isResource = event && event.target && event.target !== window && event.target.tagName;
        track('dashboard_error', {
            error_type: isResource ? 'resource' : 'script',
            dashboard_version: version,
        });
    }, true);
})();
