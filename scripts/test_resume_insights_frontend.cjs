const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const path = require('node:path');
const test = require('node:test');
const vm = require('node:vm');

const script = readFileSync(path.join(__dirname, '../static/js/resume_insights.js'), 'utf8');

class TestElement {
    constructor(tag = 'div') {
        this.tag = tag;
        this.children = [];
        this.attributes = new Map();
        this.events = new Map();
        this.selectors = new Map();
        this.classList = {toggle() {}};
        this.className = '';
        this.hidden = false;
        this._text = '';
    }

    get childElementCount() { return this.children.length; }
    get textContent() { return this._text + this.children.map((child) => child.textContent).join(' '); }
    set textContent(value) { this._text = String(value); this.children = []; }
    set innerHTML(_) { throw new Error('HTML insertion is unsafe'); }
    querySelector(selector) { return this.selectors.get(selector); }
    append(...children) { this.children.push(...children); }
    replaceChildren(...children) { this.children = children; }
    addEventListener(event, handler) { this.events.set(event, handler); }
    setAttribute(key, value) { this.attributes.set(key, value); }
    hasAttribute(key) { return this.attributes.has(key); }
    removeAttribute(key) { this.attributes.delete(key); }
    focus() { this.focused = true; }
}

function mounted(fetchMock) {
    const panel = new TestElement();
    const form = new TestElement('form');
    const button = new TestElement('button');
    const consent = new TestElement('input');
    const csrf = {value: 'test-csrf-token'};
    const status = new TestElement('span');
    const spinner = new TestElement('span');
    const error = new TestElement();
    const results = new TestElement();
    const content = new TestElement();
    status.parentElement = new TestElement();
    consent.checked = false;
    results.hidden = true;
    form.action = 'http://localhost/resume/insights/42/';
    form.elements = new Map([['consent', consent], ['csrfmiddlewaretoken', csrf]]);
    form.elements.namedItem = (name) => form.elements.get(name);
    form.selectors.set('button[type="submit"]', button);
    panel.selectors = new Map([
        ['form', form], ['[data-ai-spinner]', spinner], ['[data-ai-status]', status],
        ['[data-ai-error]', error], ['[data-ai-results]', results], ['[data-ai-content]', content],
    ]);

    const requests = [];
    const timers = [];
    let now = 1_000_000;
    const fakeDate = {now: () => now, parse: Date.parse};
    class FakeFormData extends Map {
        constructor(source) {
            assert.equal(source, form);
            super([['mode', 'demo'], ['consent', '1'], ['csrfmiddlewaretoken', csrf.value]]);
        }
    }
    vm.runInNewContext(script, {
        document: {getElementById: () => panel, createElement: (tag) => new TestElement(tag)},
        window: {setTimeout: (callback, delay) => timers.push({callback, delay})},
        FormData: FakeFormData,
        Date: fakeDate,
        fetch: (...args) => { requests.push(args); return fetchMock(...args); },
    });
    function advanceTimer() {
        const {callback, delay} = timers.shift();
        now += delay;
        callback();
    }
    return {
        button, consent, spinner, status, error, results, content, requests, timers,
        submit: () => form.events.get('submit')({preventDefault() {}}),
        advanceTimer,
    };
}

function response(payload, status = 200, extraHeaders = {}) {
    const headers = new Headers({'Content-Type': 'application/json', ...extraHeaders});
    return {ok: status >= 200 && status < 300, status, headers, json: async () => payload};
}

function demo(cached = false) {
    const item = {
        requirement: 'Django', job_evidence: 'Django', resume_evidence: 'Built a library catalog.',
        explanation: 'The catalog demonstrates a Django project.',
    };
    const suggestion = {suggestion: 'Lead with the catalog.', resume_evidence: item.resume_evidence};
    return {
        mode: 'demo', cached,
        insights: {
            semantic_matching: {
                matched: [item], partially_matched: [{...item, requirement: 'Query optimization'}],
                missing: [{requirement: 'Docker', job_evidence: 'The job requires Docker.'}],
            },
            resume_feedback: {
                professional_summary: [suggestion], project_descriptions: [suggestion],
                bullet_points: [suggestion], technical_skills: [suggestion],
                keywords: [{...suggestion, keyword: 'Django'}],
            },
            skill_gap_recommendations: [{
                requirement: 'Docker', priority: 'high', topics: ['Dockerfiles'], practice: 'Build a local image.',
            }],
        },
    };
}

test('page initialization is idle and submitting without consent focuses the checkbox', async () => {
    const ui = mounted(() => assert.fail('Unexpected request'));
    assert.equal(ui.requests.length, 0);
    assert.equal(ui.spinner.hidden, true);
    assert.equal(ui.button.disabled, false);
    await ui.submit();
    assert.match(ui.error.textContent, /agree to send/);
    assert.equal(ui.consent.focused, true);
    assert.equal(ui.requests.length, 0);
});

test('sends one same-origin CSRF POST, shows loading, and renders all three sections', async () => {
    let finish;
    const ui = mounted(() => new Promise((resolve) => { finish = resolve; }));
    ui.consent.checked = true;
    const pending = ui.submit();
    assert.equal(ui.button.disabled, true);
    assert.equal(ui.spinner.hidden, false);
    assert.equal(ui.results.attributes.get('aria-busy'), 'true');
    assert.match(ui.status.textContent, /Generating AI insights/);
    await ui.submit();
    assert.equal(ui.requests.length, 1);
    const [target, request] = ui.requests[0];
    assert.match(target, /\/resume\/insights\/42\/$/);
    assert.equal(request.method, 'POST');
    assert.equal(request.credentials, 'same-origin');
    assert.equal(request.headers['X-CSRFToken'], 'test-csrf-token');
    assert.deepEqual([...request.body], [['mode', 'demo'], ['consent', '1'], ['csrfmiddlewaretoken', 'test-csrf-token']]);

    finish(response(demo()));
    await pending;
    assert.equal(ui.results.hidden, false);
    assert.equal(ui.button.disabled, false);
    assert.equal(ui.spinner.hidden, true);
    assert.equal(ui.results.attributes.get('aria-busy'), 'false');
    for (const label of [
        'Semantic matching', 'Partially matched', 'Resume evidence', 'Job requirement',
        'Resume feedback', 'Professional summary', 'Project descriptions', 'Bullet points',
        'Technical skills', 'Relevant keywords', 'Skill-gap recommendations',
        'Priority: high', 'Dockerfiles', 'Build a local image.',
    ]) assert.ok(ui.content.textContent.includes(label), label);
    assert.doesNotMatch(ui.content.textContent, /\d+%/);
});

test('renders cached results and gracefully handles empty sections', async () => {
    const payload = demo(true);
    payload.insights.semantic_matching.partially_matched = [];
    payload.insights.skill_gap_recommendations = [];
    payload.insights.resume_feedback = Object.fromEntries(
        Object.keys(payload.insights.resume_feedback).map((key) => [key, []]),
    );
    const ui = mounted(async () => response(payload));
    ui.consent.checked = true;
    await ui.submit();
    assert.match(ui.status.textContent, /saved fictional demo insights/);
    assert.match(ui.content.textContent, /None in this example/);
    assert.match(ui.content.textContent, /No feedback suggestions/);
    assert.match(ui.content.textContent, /No learning recommendations/);
});

test('renders HTML-like AI strings as text', async () => {
    const payload = demo();
    const untrusted = '<img src=x onerror=alert(1)>';
    payload.insights.resume_feedback.bullet_points[0].suggestion = untrusted;
    const ui = mounted(async () => response(payload));
    ui.consent.checked = true;
    await ui.submit();
    assert.ok(ui.content.textContent.includes(untrusted));
    function tags(node) { return [node.tag, ...node.children.flatMap(tags)]; }
    assert.ok(!tags(ui.content).includes('img'));
});

test('shows controlled messages for backend, network, and malformed responses', async () => {
    const cases = [
        [() => response({error: {code: 'authentication_required'}}, 401), /session has expired/],
        [() => response(null, 403, {'Content-Type': 'text/html'}), /security token/],
        [() => response({error: {code: 'timeout'}}, 504), /too long/],
        [() => response({error: {code: 'rate_limit'}}, 429), /usage limit/],
        [() => response({error: {code: 'invalid_model'}}, 503), /configuration issue/],
        [() => response({error: {code: 'network_error'}}, 503), /server could not reach Gemini/],
        [() => response({error: {code: 'unknown', message: 'PRIVATE'}}, 500), /temporarily unavailable/],
        [() => { throw new Error('PRIVATE'); }, /Could not reach the demo/],
        [() => response({mode: 'demo', cached: false, insights: {}}), /unexpected response/],
    ];
    for (const [fetchMock, expected] of cases) {
        const ui = mounted(fetchMock);
        ui.consent.checked = true;
        await ui.submit();
        assert.match(ui.error.textContent, expected);
        assert.doesNotMatch(ui.error.textContent, /PRIVATE/);
        assert.equal(ui.button.disabled, false);
        assert.equal(ui.spinner.hidden, true);
        assert.equal(ui.results.hidden, true);
    }
});

test('keeps the button disabled for Retry-After and permits another request afterward', async () => {
    for (const header of ['5', new Date(1_005_000).toUTCString()]) {
        const ui = mounted(async () => response({error: {code: 'demo_cooldown'}}, 429, {'Retry-After': header}));
        ui.consent.checked = true;
        await ui.submit();
        assert.match(ui.error.textContent, /started recently/);
        assert.match(ui.status.textContent, /5 seconds/);
        assert.equal(ui.button.disabled, true);
        assert.equal(ui.spinner.hidden, true);
        await ui.submit();
        assert.equal(ui.requests.length, 1);
        ui.advanceTimer();
        assert.equal(ui.button.disabled, false);
        await ui.submit();
        assert.equal(ui.requests.length, 2);
    }
});
