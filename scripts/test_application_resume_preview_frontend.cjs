const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const path = require('node:path');
const test = require('node:test');
const vm = require('node:vm');

const script = readFileSync(path.join(__dirname, '../static/js/application_resume_preview.js'), 'utf8');

function element() {
    return {
        events: {}, attrs: {}, children: [], style: {}, hidden: false,
        addEventListener(name, handler) { this.events[name] = handler; },
        setAttribute(name, value) { this.attrs[name] = value; },
        append(child) { this.children.push(child); },
        replaceChildren(...children) { this.children = children; },
        focus() { this.focused = true; },
        set innerHTML(_) { assert.fail('Preview should render only text and elements'); },
    };
}

function mount(fetchMock, initialSource = '') {
    const source = {name: 'resume_source', value: initialSource};
    const upload = Object.assign(element(), {files: []});
    const update = {checked: true};
    const draft = {value: 'Unsubmitted cover letter'};
    const button = element();
    const fieldError = element();
    const nodes = new Map();
    const fields = new Map([['resume_source', source], ['resume', upload], ['cover_letter', draft],
        ['update_profile_resume', update], ['csrfmiddlewaretoken', {value: 'masked-token'}]]);
    const form = Object.assign(element(), {
        dataset: {previewUrl: '/applications/apply/42/analyze/'},
        elements: {namedItem: (name) => fields.get(name)},
        querySelector(selector) {
            if (selector === '#analyze-application-resume') return button;
            if (selector === '#resume-source-new') return {set checked(value) { if (value) source.value = 'new'; }};
            if (!nodes.has(selector)) nodes.set(selector, element());
            return nodes.get(selector);
        },
        querySelectorAll() { return [fieldError]; },
    });
    const requests = [];
    vm.runInNewContext(script, {
        document: {getElementById: () => form, createElement: (tag) => Object.assign(element(), {tag})},
        AbortController, FormData,
        fetch: (url, options) => { requests.push({url, options}); return fetchMock(); },
    });
    return {
        source, upload, update, draft, button, requests, fieldError,
        find: (name) => form.querySelector(`[data-preview-${name}]`),
        change: (target) => form.events.change({target}),
        run: () => button.events.click(),
    };
}

const analysis = {
    score: 50, total_required: 2, total_matched: 1,
    matched_skills: ['django'], missing_skills: ['<img src=x>'], improvement_suggestions: ['Use an example.'],
    skill_suggestions: [
        {skill: 'Docker', resource_url: 'https://docs.docker.com/get-started/'},
        {skill: 'Unknown', resource_url: 'javascript:alert(1)'},
    ],
};
const answer = (payload = analysis, status = 200) => ({ok: status === 200, status, json: async () => payload});

test('loads only the preview and preserves the cover letter and profile settings', async () => {
    const ui = mount(async () => answer(), 'existing');
    assert.equal(ui.requests.length, 0);
    assert.equal(ui.upload.disabled, true);
    await ui.run();
    const {url, options} = ui.requests[0];
    assert.equal(url, '/applications/apply/42/analyze/');
    assert.equal(options.method, 'POST');
    assert.equal(options.headers['X-CSRFToken'], 'masked-token');
    assert.deepEqual([...options.body.entries()], [['resume_source', 'existing']]);
    assert.equal(ui.draft.value, 'Unsubmitted cover letter');
    assert.equal(ui.update.checked, true);
    assert.equal(ui.find('score').textContent, 'Rule-based match: 50%');
    assert.equal(ui.find('count').textContent, '1 of 2 required skills matched');
    assert.equal(ui.find('missing').children[0].textContent, '<img src=x>');
    assert.equal(ui.find('resources').children[0].children[0].href, 'https://docs.docker.com/get-started/');
    assert.equal(ui.find('resources').children[1].children.length, 0);
});

test('clears old errors and ignores an in-flight response after the selected file changes', async () => {
    const resolve = [];
    const ui = mount(() => new Promise((done) => resolve.push(done)), 'new');
    ui.upload.files = [new Blob(['first'], {type: 'application/pdf'})];
    const first = ui.run();
    assert.equal(ui.button.disabled, true);
    assert.equal(ui.find('spinner').hidden, false);
    assert.equal(ui.requests[0].options.body.has('resume'), true);
    ui.upload.files = [new Blob(['second'], {type: 'application/pdf'})];
    ui.change(ui.upload);
    assert.equal(ui.fieldError.hidden, true);
    assert.equal(ui.requests[0].options.signal.aborted, true);
    assert.equal(ui.find('results').hidden, true);
    const second = ui.run();
    resolve[1](answer({...analysis, score: 100}));
    await second;
    resolve[0](answer());
    await first;
    assert.equal(ui.find('score').textContent, 'Rule-based match: 100%');
    assert.equal(ui.button.disabled, false);
    assert.equal(ui.find('spinner').hidden, true);
    ui.source.value = 'existing';
    ui.change(ui.source);
    assert.equal(ui.find('results').hidden, true);
    assert.equal(ui.upload.disabled, true);
});

test('displays validation errors without losing the selected file or draft', async () => {
    const ui = mount(async () => answer({errors: {resume: [{message: 'This file is not a valid PDF.'}]}}, 400), 'new');
    const file = new Blob(['not a PDF']);
    ui.upload.files = [file];
    await ui.run();
    assert.equal(ui.find('error').textContent, 'This file is not a valid PDF.');
    assert.equal(ui.upload.files[0], file);
    assert.equal(ui.draft.value, 'Unsubmitted cover letter');
    assert.equal(ui.button.disabled, false);
    ui.source.value = 'existing';
    ui.change(ui.source);
    assert.equal(ui.find('error').textContent, '');
});
