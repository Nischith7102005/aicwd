#!/usr/bin/env node
/**
 * Verify frontend/ab.js without a browser.
 *
 *   node "experiments/dashboard-redesign/test_ab.js"
 *
 * It builds a minimal DOM shim, runs the real file, and asserts:
 *   - assignment for the current dashboard, a redesign build, the launch-day
 *     switch and the ?v= QA override;
 *   - non-dashboard pages stay untagged (so the funnel is not polluted);
 *   - the exposure event fires once per browser per variant;
 *   - every behavioural event carries dashboard_version;
 *   - repeated clicks do not inflate interaction counts, and the deep-workflow
 *     key event fires at most once per visit.
 */
'use strict';

const fs = require('fs');
const path = require('path');
const vm = require('vm');

const AB_PATH = path.join(__dirname, '..', '..', 'frontend', 'ab.js');
const SOURCE = fs.readFileSync(AB_PATH, 'utf8');

let failures = 0;
function check(label, condition, detail = '') {
    const status = condition ? 'PASS' : 'FAIL';
    console.log(`  ${status}  ${label}${!condition && detail ? `  (${detail})` : ''}`);
    if (!condition) failures += 1;
}

function load({ pathname = '/dashboard.html', search = '', currentVersion = null, store = {} } = {}) {
    let src = SOURCE;
    if (currentVersion) {
        src = src.replace("var CURRENT_VERSION = 'A_control';", `var CURRENT_VERSION = '${currentVersion}';`);
    }
    const tracked = [];
    const documentHandlers = { click: [] };
    const windowHandlers = [];
    const window = {
        location: { pathname, search },
        localStorage: {
            getItem: (key) => (key in store ? store[key] : null),
            setItem: (key, value) => { store[key] = String(value); },
        },
        performance: { timing: { navigationStart: Date.now() - 800 } },
        addEventListener: (type, fn) => windowHandlers.push([type, fn]),
        trackEvent: (name, params) => tracked.push({ name, params }),
        trackUser: (params) => tracked.push({ name: '$set', params }),
    };
    const sandbox = {
        console,
        URLSearchParams,
        Math,
        Date,
        setTimeout: (fn) => fn(),
        document: { addEventListener: (type, fn) => { if (documentHandlers[type]) documentHandlers[type].push(fn); } },
        window,
    };
    vm.createContext(sandbox);
    vm.runInContext(src, sandbox);
    return { tracked, documentHandlers, windowHandlers, window };
}

const click = (handlers, selector) => handlers.click[0]({
    target: {
        closest: (list) => (list.split(',').map((s) => s.trim()).includes(selector)
            ? { matches: (sel) => sel.split(',').map((s) => s.trim()).includes(selector) }
            : null),
    },
});

console.log('Version assignment');
const cases = [
    ['current dashboard is the control', { pathname: '/dashboard.html' }, 'A_control'],
    ['same file after launch day switch', { pathname: '/dashboard.html', currentVersion: 'B_redesign' }, 'B_redesign'],
    ['redesign build file is the variant', { pathname: '/dashboard-v2.html' }, 'B_redesign'],
    ['?v=b QA override', { pathname: '/dashboard.html', search: '?v=b' }, 'B_redesign'],
    ['non-dashboard page is untagged', { pathname: '/index.html' }, undefined],
];
for (const [label, options, expected] of cases) {
    const env = load(options);
    const actual = env.window.AB ? env.window.AB.version : undefined;
    check(label, actual === expected, `got ${String(actual)}`);
}

console.log('\nExposure event');
{
    const store = {};
    const first = load({ store });
    const second = load({ store });
    const count = (env) => env.tracked.filter((e) => e.name === 'experiment_impression').length;
    check('fires on first visit', count(first) === 1);
    check('does not repeat for the same variant', count(second) === 0);
    const impression = first.tracked.find((e) => e.name === 'experiment_impression');
    check('carries experiment and variant', impression
        && impression.params.experiment_name === 'dashboard_redesign'
        && impression.params.experiment_variant === 'A_control');
    check('user property is set first', first.tracked[0].name === '$set');
}

console.log('\nBehavioural signals');
{
    const env = load();
    click(env.documentHandlers, 'canvas');
    click(env.documentHandlers, 'button');
    click(env.documentHandlers, 'button');
    click(env.documentHandlers, 'canvas');
    click(env.documentHandlers, 'a[href]');
    click(env.documentHandlers, 'select');
    env.windowHandlers.find(([t]) => t === 'error')[1]({ target: { tagName: 'SCRIPT' } });
    env.windowHandlers.find(([t]) => t === 'load')[1]();

    const names = env.tracked.map((e) => e.name);
    const interactions = env.tracked.filter((e) => e.name === 'dashboard_interaction');
    check('four distinct interaction kinds recorded', interactions.length === 4,
        interactions.map((e) => e.params.element_kind).join(','));
    check('kinds are chart, control, nav, filter',
        interactions.map((e) => e.params.element_kind).join(',') === 'chart,control,nav,filter');
    check('deep workflow fires exactly once', names.filter((n) => n === 'dashboard_deep_workflow').length === 1);
    check('repeated clicks do not inflate counts', interactions.length === 4, String(interactions.length));
    check('errors recorded', env.tracked.some((e) => e.name === 'dashboard_error' && e.params.error_type === 'resource'));
    check('load time recorded', env.tracked.some((e) => e.name === 'dashboard_ready' && e.params.load_ms > 0));
    check('every event carries dashboard_version',
        env.tracked.filter((e) => e.name !== '$set').every((e) => e.params.dashboard_version === 'A_control'));
}

console.log();
if (failures) {
    console.log(`FAILED: ${failures} check(s).`);
    process.exit(1);
}
console.log('All ab.js checks passed.');
