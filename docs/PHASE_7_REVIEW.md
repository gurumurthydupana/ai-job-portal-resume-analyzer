# Phase 7 release review

## Verification

| Check | Result |
| --- | --- |
| Clean Python 3.12 Windows environment | Fully pinned install and `pip check` passed |
| Django and JavaScript | 73 Django tests and 9 JavaScript tests passed using isolated data |
| Django health and migrations | System checks reported zero issues. No migration changes. Migration and static collection succeeded with disposable storage |
| Production-style Windows test | Verified HTTP redirect, trusted-proxy HTTPS simulation, secure cookies, CSRF, HSTS, clickjacking and content-type headers, and WhiteNoise manifest asset serving. Deployment check warned about HSTS subdomain coverage and preload, both intentionally deferred |
| Dependency advisories | pip-audit 2.10.1 found no known vulnerabilities in the final Windows release packages plus Gunicorn 27.0.1 package metadata. The Phase 6 Windows reference flagged Pillow 10.4.0, DRF 3.17.2 and pip 24.0. The initial release run flagged three DRF advisories whose fixed version was 3.18.2 |
| Linux | All Python 3.12 x86-64 Linux wheels resolved and downloaded. This Windows host has no WSL distribution, Docker or Podman. Gunicorn startup and Linux PDF resource limits still need a runtime rehearsal |

| Package | Phase 6 | Phase 7 |
| --- | --- | --- |
| Django | 5.2.20 | 5.2.20 |
| Django REST Framework | 3.17.2 | 3.18.3 |
| PDFPlumber / PDFMiner | 0.11.9 / 20251230 | 0.11.11 / 20260107 |
| Pillow | 10.4.0 | 13.0.0 |
| Gunicorn | 22.0.0 | 27.0.1, Linux |
| pip build tool | 24.0 in the reference environment | 26.3 |
| WhiteNoise / Google Gen AI / Pydantic / HTTPX2 | 6.12.0 / 3.7.0 / 2.14.4 / 2.17.2 | Same |

These are the candidate release pins. The existing Windows environment and running site are separate. The advisory scan checks published package advisories. It does not inspect the host operating system or prove the absence of undisclosed defects. Re-audit after dependency changes.

## Hosting choices

Estimates are in USD for a hobby workspace in December 2026. The estimates exclude taxes, optional services, and usage overages. [Render Python hosting and pricing](https://render.com/hosting/python) · [Render compute and disk pricing](https://render.com/pricing?sid=14a59a34-8dc1-4289-be9b-09894852e93b) · [R2 pricing](https://developers.cloudflare.com/r2/pricing/)

| Option | Approximate monthly cost | Persistence and operational tradeoffs |
| --- | --- | --- |
| A. Render Free with fictional data | **$0** within free quotas | SQLite and uploaded files are ephemeral. Restarts, deploys, and spin-down can erase them. Re-create demo fixtures rather than promising backup or recovery. Managed TLS, restricted PDF access, one worker, cold starts and limited CPU. Suitable for a short portfolio walkthrough after staging |
| B. Single Render instance and disk | **About $7.25** with $7 compute plus a 1 GB disk at $0.25 per GB | Put SQLite and the two separate media directories on the disk. Protect access with application authorization and restrictive permissions. Back up the SQLite database and files together and test restoration from an independent backup. Straightforward for one instance, with SQLite write and disk scaling limits |
| C. Managed PostgreSQL and private R2 object storage | **From about $13**, using $7 compute and $6 database compute. Add database storage, backups or usage charges as applicable. R2 can be $0 within its Standard storage and request allowance | Separate managed database and PDF object retention. Requires a tested database driver, private bucket, scoped credentials, app-authorized downloads, a shared configuration across workers, and backups and restore tests for both services. Easier to scale, with more operational work. Free Render Postgres expires after 30 days |

Start with **Option A** for a fictional showcase after approving a deployment and passing the Linux and hosted smoke checks. Choose **Option B** if reliable persistence matters for a small single-instance portfolio and the budget is approved. Option C requires storage integration and operations beyond the current release. Never copy local applicant data into the demo. [Render Free limits](https://render.com/docs/free) · [Render persistent disks](https://render.com/docs/disks)

Keep the Gemini key unset on an unrestricted demo at first. When choosing to demonstrate it, inject the key privately and use a single worker, the existing one-hour user/job cache and one-minute per-user cooldown, and the provider's free-project quota. Clear app or worker restarts also clear the cooldown. Multiple user accounts can still consume the project's quota, and multiple workers would need shared counters for consistent limits. The rule-based analyzer works when the Gemini key is absent.

## Linux rehearsal

Run this in a clean copy of the reviewed source on an already available Linux machine with Python 3.12, preferably matching Render's Python patch. Use Node.js with the built-in test runner. Keep the copy free of your local `.env`, database, PDFs and profile photos.

```bash
set -e
run_dir="$(mktemp -d)"
python3.12 -m venv "$run_dir/release"
python3.12 -m venv "$run_dir/audit"
py="$run_dir/release/bin/python"
"$py" -m pip install pip==26.3
"$py" -m pip install -r requirements.txt
"$py" -m pip check
"$run_dir/audit/bin/python" -m pip install pip-audit==2.10.1
release_packages="$("$py" -c 'import sysconfig; print(sysconfig.get_path("purelib"))')"
"$run_dir/audit/bin/python" -m pip_audit --path "$release_packages"

export DJANGO_PRODUCTION=False DEBUG=True
export DB_ENGINE=django.db.backends.sqlite3 DB_NAME=:memory:
export SECRET_KEY='synthetic-linux-rehearsal-only-7dsHNrc4P83_DHqt'
export MEDIA_ROOT="$run_dir/media" APPLICATION_RESUME_ROOT="$run_dir/private"
export GEMINI_CONFIG_SOURCE=environment
unset GEMINI_API_KEY
"$py" manage.py test
"$py" manage.py check
"$py" manage.py makemigrations --check --dry-run
node --test scripts/test_resume_insights_frontend.cjs scripts/test_application_resume_preview_frontend.cjs

export DJANGO_PRODUCTION=True DEBUG=False
export DB_NAME="$run_dir/staging.sqlite3"
export ALLOWED_HOSTS=localhost CSRF_TRUSTED_ORIGINS=https://localhost:8010
export SECURE_SSL_REDIRECT=True TRUST_PROXY_HTTPS_HEADER=True SECURE_HSTS_SECONDS=300
"$py" manage.py check --deploy
"$py" manage.py migrate --plan
"$py" manage.py migrate --noinput
"$py" manage.py collectstatic --noinput
"$run_dir/release/bin/gunicorn" --check-config config.wsgi:application
"$run_dir/release/bin/gunicorn" config.wsgi:application --bind 127.0.0.1:8010 --workers 1
```

In a second terminal, check that `curl -I http://localhost:8010/accounts/login/` returns a redirect and that `curl -I -H 'X-Forwarded-Proto: https' http://localhost:8010/accounts/login/` returns 200 with HSTS, frame denial and nosniff. Request one hashed JavaScript path from `staticfiles/staticfiles.json` with the same simulated proxy header and expect 200. These are loopback tests of Django's proxy behavior. Stop Gunicorn with Ctrl+C when finished. The regression suite exercises both resume choices, repeated preview, submission, private downloads, and the mocked Gemini workflow. In approved hosted staging, separately verify real TLS, proxy header sanitization, CSRF, an ordinary sign-in, private PDF access and request-size enforcement. Keep HSTS preload and subdomain coverage off until the entire intended domain setup is confirmed. [Django deployment checklist](https://docs.djangoproject.com/en/5.2/howto/deployment/checklist/) · [Render TLS](https://render.com/docs/tls)

## Stage only after approval

Branch `feature/gemini-resume-insights` contains unstaged changes and has no configured remote. Use the exact file list below for the combined feature and hardening commit. The scan checked common private-key and provider-token shapes in the proposed files and reachable history. It found zero matches and no tracked paths matching the private-file patterns. Review commit-author email settings before publication if identity privacy matters, and review the staged diff again before committing.

Recommended message `feat: add private resume workflows and harden portfolio release`

```text
.env.example
.gitignore
README.md
accounts/forms.py
accounts/urls.py
accounts/views.py
applications/api_views.py
applications/forms.py
applications/migrations/0002_application_submitted_resume.py
applications/models.py
applications/resumes.py
applications/serializers.py
applications/storage.py
applications/tests.py
applications/urls.py
applications/views.py
config/settings.py
config/test_settings.py
config/urls.py
docs/API_REFERENCE.md
docs/INTERVIEW_PREPARATION.md
docs/PHASE_7_REVIEW.md
docs/STUDY_GUIDE.md
jobs/api_views.py
jobs/forms.py
jobs/management/commands/seed_data.py
jobs/serializers.py
jobs/tests.py
jobs/views.py
render.yaml
requirements.txt
resume_analyzer/ai_schema.py
resume_analyzer/ai_service.py
resume_analyzer/demo_insights.py
resume_analyzer/pdf.py
resume_analyzer/test_ai_service.py
resume_analyzer/test_insights_views.py
resume_analyzer/test_pdf.py
resume_analyzer/test_portal_regression.py
resume_analyzer/test_restored_portal_pages.py
resume_analyzer/urls.py
resume_analyzer/utils.py
resume_analyzer/views.py
scripts/test_application_resume_preview_frontend.cjs
scripts/test_gemini_connection.py
scripts/test_resume_insights_frontend.cjs
static/js/application_resume_preview.js
static/js/resume_insights.js
templates/accounts/profile.html
templates/accounts/profile_resume_field.html
templates/accounts/public_profile.html
templates/applications/application_detail.html
templates/applications/apply.html
templates/applications/job_applicants.html
templates/base.html
templates/jobs/delete_job_confirm.html
templates/jobs/edit_job.html
templates/jobs/job_detail.html
templates/jobs/my_jobs.html
templates/resume_analyzer/_ai_insights.html
templates/resume_analyzer/analyze.html
```

## Open release decisions

- Approve the Linux execution environment and hosted staging. Validate CPU/memory limits and proxy behavior there. Keep request-size and abuse controls in front of public uploads.
- Approve the reviewed Git stage list and author identity before committing, adding a remote or pushing. Approval for deployment is separate.
- Choose disposable fictional storage or approve a durable budget and backup policy. Production email delivery and profile-picture serving also need platform configuration if used.
- Approve any switch of the working virtual environment. Keep the real database and uploads local.
