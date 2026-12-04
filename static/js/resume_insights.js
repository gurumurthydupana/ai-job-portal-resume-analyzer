(() => {
    'use strict';

    const panel = document.getElementById('ai-insights-demo');
    if (!panel) return;

    const form = panel.querySelector('form');
    const consent = form.elements.namedItem('consent');
    const button = form.querySelector('button[type="submit"]');
    const spinner = panel.querySelector('[data-ai-spinner]');
    const status = panel.querySelector('[data-ai-status]');
    const error = panel.querySelector('[data-ai-error]');
    const results = panel.querySelector('[data-ai-results]');
    const content = panel.querySelector('[data-ai-content]');

    const matchGroups = [
        {key: 'matched', label: 'Matched', color: 'bg-success', evidence: true},
        {key: 'partially_matched', label: 'Partially matched', color: 'bg-warning text-dark', evidence: true},
        {key: 'missing', label: 'Missing', color: 'bg-danger', evidence: false},
    ];
    const feedbackGroups = [
        {key: 'professional_summary', label: 'Professional summary'},
        {key: 'project_descriptions', label: 'Project descriptions'},
        {key: 'bullet_points', label: 'Bullet points'},
        {key: 'technical_skills', label: 'Technical skills'},
        {key: 'keywords', label: 'Relevant keywords'},
    ];
    const priorityColors = new Map([
        ['high', 'bg-danger'], ['medium', 'bg-warning text-dark'], ['low', 'bg-secondary'],
    ]);
    const errorMessages = new Map([
        ['authentication_required', 'Your session has expired. Sign in again to use the demo.'],
        ['job_seeker_required', 'The AI demo is available to job seekers only.'],
        ['job_not_found', 'This job is no longer available. Select another active job.'],
        ['consent_required', 'Please agree to send the fictional example to Gemini first.'],
        ['timeout', 'Gemini took too long to respond. Please try again later.'],
        ['rate_limit', 'Gemini has reached its usage limit. Please try again later.'],
        ['demo_cooldown', 'A demo request was started recently. Please wait before trying again.'],
        ['missing_api_key', 'The AI demo is temporarily unavailable due to a configuration issue.'],
        ['invalid_api_key', 'The AI demo is temporarily unavailable due to a configuration issue.'],
        ['invalid_model', 'The AI demo is temporarily unavailable due to a configuration issue.'],
        ['network_error', 'The server could not reach Gemini. Please try again later.'],
        ['empty_response', 'Gemini returned no demo insights. Please try again later.'],
        ['invalid_response', 'The AI demo returned an unexpected response. Please try again later.'],
    ]);
    const unexpectedResponse = 'The AI demo returned an unexpected response. Please try again later.';

    let inFlight = false;
    let retryUntil = 0;

    function element(tag, classes, text) {
        const node = document.createElement(tag);
        node.className = classes;
        if (text !== undefined) node.textContent = text;
        return node;
    }

    function isText(value) {
        return typeof value === 'string' && value.trim().length > 0;
    }

    function readItems(items, fields) {
        if (!Array.isArray(items) || items.some((item) => !item || !fields.every((field) => isText(item[field])))) {
            throw new TypeError('Unexpected demo results');
        }
        return items;
    }

    function addEvidence(parent, label, quote) {
        const evidence = element('blockquote', 'border-start ps-2 small text-muted text-break mb-0');
        evidence.append(element('strong', 'd-block', label), element('span', '', quote));
        parent.append(evidence);
    }

    function renderMatches(matches) {
        const section = element('section', 'mb-4');
        const row = element('div', 'row g-3');
        section.append(element('h6', 'fw-bold', 'Semantic matching'), row);
        for (const group of matchGroups) {
            const fields = ['requirement', 'job_evidence'];
            if (group.evidence) fields.push('resume_evidence', 'explanation');
            const items = readItems(matches?.[group.key], fields);
            const column = element('div', 'col-lg-4');
            const card = element('div', 'border rounded p-3 h-100');
            const heading = element('h6', 'mb-2');
            heading.append(element('span', `badge ${group.color}`, group.label));
            card.append(heading);
            if (items.length === 0) {
                card.append(element('p', 'small text-muted mb-0', 'None in this example.'));
            } else {
                const list = element('ul', 'list-unstyled mb-0');
                for (const item of items) {
                    const entry = element('li', 'mb-2');
                    entry.append(element('div', 'fw-semibold text-break', item.requirement));
                    if (group.evidence) {
                        entry.append(element('p', 'small text-break mb-1', item.explanation));
                        addEvidence(entry, 'Resume evidence', item.resume_evidence);
                    } else {
                        addEvidence(entry, 'Job requirement', item.job_evidence);
                    }
                    list.append(entry);
                }
                card.append(list);
            }
            column.append(card);
            row.append(column);
        }
        return section;
    }

    function renderFeedback(feedback) {
        const section = element('section', 'mb-4');
        const row = element('div', 'row g-3');
        section.append(element('h6', 'fw-bold', 'Resume feedback'));
        for (const group of feedbackGroups) {
            const fields = ['suggestion', 'resume_evidence'];
            if (group.key === 'keywords') fields.push('keyword');
            const items = readItems(feedback?.[group.key], fields);
            if (items.length === 0) continue;
            const column = element('div', 'col-lg-6');
            const card = element('div', 'border rounded p-3 h-100');
            const list = element('ul', 'list-unstyled mb-0');
            card.append(element('h6', 'fw-semibold', group.label), list);
            for (const item of items) {
                const entry = element('li', 'mb-2');
                if (item.keyword) entry.append(element('strong', 'd-block text-break', item.keyword));
                entry.append(element('p', 'small text-break mb-1', item.suggestion));
                addEvidence(entry, 'Resume evidence', item.resume_evidence);
                list.append(entry);
            }
            column.append(card);
            row.append(column);
        }
        if (row.childElementCount) section.append(row);
        else section.append(element('p', 'small text-muted mb-0', 'No feedback suggestions for this example.'));
        return section;
    }

    function renderGaps(items) {
        const section = element('section', '');
        section.append(element('h6', 'fw-bold', 'Skill-gap recommendations'));
        const gaps = readItems(items, ['requirement', 'priority', 'practice']);
        if (gaps.length === 0) {
            section.append(element('p', 'small text-muted mb-0', 'No learning recommendations for this example.'));
            return section;
        }
        const row = element('div', 'row g-3');
        for (const gap of gaps) {
            const color = priorityColors.get(gap.priority);
            if (!color || !Array.isArray(gap.topics) || !gap.topics.length || !gap.topics.every(isText)) {
                throw new TypeError('Unexpected learning recommendation');
            }
            const column = element('div', 'col-lg-6');
            const card = element('div', 'border rounded p-3 h-100');
            const topics = element('ul', 'small ps-3 mb-2');
            for (const topic of gap.topics) topics.append(element('li', 'text-break', topic));
            card.append(
                element('h6', 'fw-semibold text-break mb-1', gap.requirement),
                element('span', `badge ${color} mb-2`, `Priority: ${gap.priority}`),
                element('div', 'small fw-semibold', 'What to learn'),
                topics,
                element('div', 'small fw-semibold', 'Practice exercise'),
                element('p', 'small text-break mb-0', gap.practice),
            );
            column.append(card);
            row.append(column);
        }
        section.append(row);
        return section;
    }

    function renderResponse(payload) {
        if (payload?.mode !== 'demo' || typeof payload.cached !== 'boolean' || !payload.insights) {
            throw new TypeError('Unexpected demo response');
        }
        const insights = payload.insights;
        content.replaceChildren(
            renderMatches(insights.semantic_matching),
            renderFeedback(insights.resume_feedback),
            renderGaps(insights.skill_gap_recommendations),
        );
        results.hidden = false;
        setStatus(payload.cached ? 'Showing saved fictional demo insights.' : 'Fictional demo insights are ready.');
    }

    function setStatus(message) {
        status.parentElement.classList.toggle('mt-3', Boolean(message));
        status.textContent = message;
    }

    function showError(message) {
        error.className = message ? 'alert alert-danger mt-3 mb-0' : '';
        error.textContent = message;
    }

    function syncControls() {
        button.disabled = inFlight || Date.now() < retryUntil;
        spinner.hidden = !inFlight;
        results.setAttribute('aria-busy', String(inFlight));
    }

    function respectRetryAfter(header) {
        if (!header) return;
        const now = Date.now();
        const until = /^\d+$/.test(header) ? now + Number(header) * 1000 : Date.parse(header);
        if (!Number.isFinite(until) || until <= now) return;
        retryUntil = until;
        const seconds = Math.ceil((until - now) / 1000);
        setStatus(`You can retry in ${seconds} ${seconds === 1 ? 'second' : 'seconds'}.`);
        function releaseWhenReady() {
            const remaining = retryUntil - Date.now();
            if (remaining > 0) {
                window.setTimeout(releaseWhenReady, Math.min(remaining, 2_147_483_647));
            } else {
                syncControls();
                setStatus('You can try again now.');
            }
        }
        window.setTimeout(releaseWhenReady, Math.min(until - now, 2_147_483_647));
    }

    function responseError(response, code) {
        if (errorMessages.has(code)) return errorMessages.get(code);
        if (response.redirected || response.status === 401) return errorMessages.get('authentication_required');
        if (response.status === 403) return 'The security token could not be verified. Refresh this page and try again.';
        if (response.status === 429) return errorMessages.get('rate_limit');
        if (response.status === 504) return errorMessages.get('timeout');
        return 'The AI demo is temporarily unavailable. Please try again later.';
    }

    consent.addEventListener('change', () => {
        if (consent.checked && consent.hasAttribute('aria-invalid')) {
            consent.removeAttribute('aria-invalid');
            showError('');
        }
    });

    form.addEventListener('submit', async (event) => {
        event.preventDefault();
        if (inFlight || Date.now() < retryUntil) return;
        if (!consent.checked) {
            showError(errorMessages.get('consent_required'));
            consent.setAttribute('aria-invalid', 'true');
            consent.focus();
            return;
        }
        consent.removeAttribute('aria-invalid');
        showError('');
        inFlight = true;
        syncControls();
        setStatus('Generating AI insights…');

        try {
            let response;
            try {
                response = await fetch(form.action, {
                    method: 'POST',
                    mode: 'same-origin',
                    credentials: 'same-origin',
                    headers: {
                        Accept: 'application/json',
                        'X-CSRFToken': form.elements.namedItem('csrfmiddlewaretoken').value,
                    },
                    body: new FormData(form),
                });
            } catch {
                setStatus('');
                showError('Could not reach the demo. Check your connection and try again.');
                return;
            }

            const payload = response.headers.get('Content-Type')?.includes('application/json')
                ? await response.json().catch(() => null)
                : null;
            if (!response.ok || response.redirected) {
                setStatus('');
                showError(responseError(response, payload?.error?.code));
                respectRetryAfter(response.headers.get('Retry-After'));
                return;
            }
            renderResponse(payload);
        } catch {
            setStatus('');
            showError(unexpectedResponse);
        } finally {
            inFlight = false;
            syncControls();
        }
    });

    syncControls();
})();
