(() => {
    'use strict';

    const form = document.getElementById('job-application-form');
    if (!form) return;

    const find = (name) => form.querySelector(`[data-preview-${name}]`);
    const button = form.querySelector('#analyze-application-resume');
    const source = form.elements.namedItem('resume_source');
    const upload = form.elements.namedItem('resume');
    const updateProfile = form.elements.namedItem('update_profile_resume');
    const status = find('status');
    const error = find('error');
    const results = find('results');
    let active = null;

    function syncControls() {
        upload.disabled = source.value === 'existing';
        upload.required = source.value === 'new';
        updateProfile.disabled = source.value !== 'new';
        button.disabled = active !== null;
        find('spinner').hidden = active === null;
        results.setAttribute('aria-busy', String(active !== null));
    }

    function showError(message = '') {
        error.className = message ? 'alert alert-danger mt-2 mb-0' : '';
        error.textContent = message;
    }

    function clearPreview() {
        if (active) active.abort();
        active = null;
        results.hidden = true;
        status.textContent = '';
        showError();
        form.querySelectorAll('[data-resume-field-error]').forEach((fieldError) => { fieldError.hidden = true; });
        syncControls();
    }

    function node(tag, text, classes = '') {
        const element = document.createElement(tag);
        element.className = classes;
        element.textContent = text;
        return element;
    }

    function renderBadges(parent, skills, color, emptyMessage) {
        parent.replaceChildren(...(skills.length
            ? skills.map((skill) => node('span', skill, `badge ${color} text-wrap me-1 mb-1`))
            : [node('span', emptyMessage, 'small text-muted')]));
    }

    function renderAnalysis(data) {
        if (!data || !Number.isFinite(data.score) || data.score < 0 || data.score > 100
            || !Number.isInteger(data.total_required) || !Number.isInteger(data.total_matched)
            || ![data.matched_skills, data.missing_skills, data.improvement_suggestions, data.skill_suggestions].every(Array.isArray)) {
            throw new Error('Invalid analysis response');
        }
        find('score').textContent = `Rule-based match: ${data.score}%`;
        find('count').textContent = `${data.total_matched} of ${data.total_required} required skills matched`;
        find('progress').setAttribute('aria-valuenow', String(data.score));
        const bar = find('bar');
        bar.style.width = `${data.score}%`;
        bar.className = `progress-bar ${data.score >= 75 ? 'bg-success' : data.score >= 50 ? 'bg-warning' : 'bg-danger'}`;
        renderBadges(find('matched'), data.matched_skills, 'bg-success', 'No listed skills matched.');
        renderBadges(find('missing'), data.missing_skills, 'bg-danger', 'No listed skills are missing.');
        find('tips').replaceChildren(...data.improvement_suggestions.map((tip) => node('li', tip, 'text-break')));
        find('resources').replaceChildren(...data.skill_suggestions.map((resource) => {
            const entry = node('li', '', 'text-break');
            const link = node('a', resource.skill);
            if (typeof resource.resource_url === 'string' && /^https:\/\//i.test(resource.resource_url)) {
                link.href = resource.resource_url;
                link.target = '_blank';
                link.rel = 'noopener noreferrer';
                entry.append(link);
            } else {
                entry.textContent = resource.skill;
            }
            return entry;
        }));
        find('advice').hidden = !data.missing_skills.length;
        results.hidden = false;
    }

    function explainFailure(response, payload) {
        if (payload?.errors) {
            return Object.values(payload.errors).flat().map((entry) => entry.message).join(' ');
        }
        if (typeof payload?.error === 'string') return payload.error;
        if (response.status === 403) return 'The request could not be verified. Refresh the page and try again.';
        if (response.status === 413) return 'The PDF is too large. Choose a PDF up to 5 MB.';
        return 'Resume analysis is temporarily unavailable. Please try again.';
    }

    form.addEventListener('change', (event) => {
        if (event.target === upload && upload.files.length) form.querySelector('#resume-source-new').checked = true;
        if (event.target === upload || event.target.name === 'resume_source') clearPreview();
    });

    button.addEventListener('click', async () => {
        if (active) return;
        clearPreview();
        const selected = source.value;
        if (!selected) {
            showError('Choose an existing or new resume to analyze.');
            return;
        }
        const file = upload.files[0];
        if (selected === 'new' && !file) {
            showError('Choose a PDF resume to upload.');
            upload.focus();
            return;
        }

        const body = new FormData();
        body.append('resume_source', selected);
        if (selected === 'new') body.append('resume', file);
        const request = new AbortController();
        active = request;
        syncControls();
        status.textContent = 'Analyzing the selected resume…';

        try {
            const response = await fetch(form.dataset.previewUrl, {
                method: 'POST', mode: 'same-origin', credentials: 'same-origin', signal: request.signal,
                headers: {Accept: 'application/json', 'X-CSRFToken': form.elements.namedItem('csrfmiddlewaretoken').value},
                body,
            });
            const payload = await response.json().catch(() => null);
            if (active !== request) return;
            if (!response.ok) {
                status.textContent = '';
                showError(explainFailure(response, payload));
                return;
            }
            renderAnalysis(payload);
            status.textContent = 'Resume match preview ready.';
        } catch {
            if (active !== request) return;
            status.textContent = '';
            showError('Could not complete the resume preview. Check your connection and try again.');
        } finally {
            if (active === request) {
                active = null;
                syncControls();
            }
        }
    });

    syncControls();
})();
