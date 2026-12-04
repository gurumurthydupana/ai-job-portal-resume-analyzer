# AI-Powered Job Portal & Resume Analyzer

> A Django job portal for applicants and recruiters. Uploaded resumes stay on the server for rule-based skill matching. A separate, consent-based Gemini demo analyzes fictional data.

[![Python](https://img.shields.io/badge/Python-3.12-blue?logo=python)](https://www.python.org/)
[![Django](https://img.shields.io/badge/Django-5.2%20LTS-green?logo=django)](https://www.djangoproject.com/)
[![Bootstrap](https://img.shields.io/badge/Bootstrap-5.3-purple?logo=bootstrap)](https://getbootstrap.com/)
[![DRF](https://img.shields.io/badge/DRF-3.18-red)](https://www.django-rest-framework.org/)

---

## Table of Contents

1. [Project Overview](#project-overview)
2. [Features](#features)
3. [Tech Stack](#tech-stack)
   - [System architecture](#system-architecture)
4. [Project Structure](#project-structure)
5. [Database Design](#database-design)
6. [Resume Analyzer — How It Works](#resume-analyzer--how-it-works)
7. [REST API Endpoints](#rest-api-endpoints)
8. [Setup & Installation](#setup--installation)
9. [Running the Project](#running-the-project)
10. [Automated Testing](#automated-testing)
11. [Deployment on Render](#deployment-on-render)
12. [Security, Privacy, and Limitations](#security-privacy-and-limitations)
13. [Interview Q&A](#interview-qa)

---

The [legacy hosted demo](https://gurumurthydupana.pythonanywhere.com) was linked from the public repository before this release. Follow the setup below to run the upgraded version locally.

## Project Overview

Applicants need a quick way to see which job requirements their resumes cover. Recruiters need a place to publish requirements and track applications. The portal connects both workflows.

- **Job Seekers** create profiles, upload PDF resumes, search jobs, apply, and receive match scores with missing skill recommendations.
- **Recruiters** post jobs, review applicants ordered by their rule-based score, and update application status.
- **The rule-based analyzer** extracts skills from an uploaded PDF with `pdfplumber`, calculates a percentage against the selected job’s required skills, and suggests learning resources.
- **The Gemini demo** uses a server-owned fictional resume and job description to demonstrate semantic matching, evidence, resume feedback, and prioritized learning suggestions.
- **REST APIs** expose job, profile, and application endpoints using Django REST Framework with JWT and session authentication.
- **Email Notifications** alert recruiters on new applications and candidates on status changes.

---

## Features

### Authentication & Roles
- Register / Login / Logout
- Custom `User` model with `role` field (`job_seeker` / `recruiter`)
- Role-based dashboards — different UI for each role
- The web registration flow creates the accompanying `Profile`

### Job Seeker
- Edit profile with skills, resume (PDF), photo, LinkedIn/GitHub links
- Advanced job search — keyword, location, employment type, experience level
- Review an application before submitting. Choose a saved resume or upload a job-specific PDF, with a separate opt-in to update the profile. The database prevents duplicate applications.
- Application history with status tracking across 6 workflow stages
- Resume match preview on the application form, with another preview after changing the selected PDF
- Full resume analysis — matched skills, missing skills, learning resources

### Recruiter
- Post, edit, close, and delete jobs from the recruiter’s own job list. The delete confirmation identifies the job and explains what happens to its applications.
- View applicants sorted by their rule-based match score and download the actual submitted PDFs for their own jobs.
- Update application status at each stage with recruiter notes
- Recruiter dashboard with posted jobs and recent applicants

### Rule-based resume analyzer
- PDF text extraction using `pdfplumber`
- Keyword matching against a categorised skills database (50+ skills)
- Match score formula: `(matched / required) * 100`
- Missing skills identified with free learning resource links
- Market skill gap analysis — top 20 in-demand skills vs. your profile
- General resume skill extraction (independent of any specific job)

### Gemini resume insights demo

- Matches, partial matches, and missing skills backed by source quotes.
- Suggestions for summaries, project descriptions, bullet points, skills, and keywords.
- Prioritized learning topics and exercises for the fictional applicant.
- Explicit consent, a single server-side API call, JSON validation, and controlled failure states.

### REST APIs (Django REST Framework)
- JWT authentication (`/api/auth/token/`)
- Job listing with search and filters (`/api/jobs/`)
- Job CRUD for recruiters (`/api/jobs/<id>/`)
- Application create/list/status update (`/api/applications/`)
- User profile endpoint (`/api/auth/me/`)

### Email Notifications
- Recruiter notified when candidate applies (with match score in email)
- Candidate notified when application status changes (with recruiter notes)
- Console backend for development; SMTP for production

### Admin Dashboard
- Django admin with custom list displays, filters, and search
- Inline profile editing alongside user
- Bulk status updates for applications

---

## Tech Stack

| Layer          | Technology                                      |
|----------------|-------------------------------------------------|
| Language       | Python 3.12                                      |
| Framework      | Django 5.2 LTS with server-rendered templates   |
| REST API       | Django REST Framework, django-filter, and SimpleJWT |
| Frontend       | HTML5, CSS3, JavaScript, Bootstrap 5.3          |
| PDF Parsing    | pdfplumber                                      |
| Forms          | django-crispy-forms + crispy-bootstrap5         |
| Database       | SQLite locally, with Django settings for a separate database |
| AI demo        | Gemini 3.5 Flash-Lite, Google Gen AI SDK 3.7.0, Pydantic, HTTPX2 |
| Static Files   | WhiteNoise                                      |
| Email          | Django email (console / SMTP)                   |
| Deployment     | Render (gunicorn)                               |
| Version Control| Git / GitHub                                    |

---

## System architecture

```mermaid
flowchart LR
    B[Browser and Bootstrap] --> D[Django views and DRF]
    D --> DB[(Users, profiles, jobs and applications)]
    M[(Private profile resume)] --> P[Select profile PDF or upload a new PDF]
    D --> P
    P -->|Preview without saving| R[PDFPlumber and rule-based skill matching]
    R -->|Score, gaps and learning links| B
    P -->|Submit application| F[Validate and score the final PDF again]
    F --> DB
    F --> Q[(Private application PDF snapshot)]
    P -->|Optional profile update on submit| M
    Q -->|Authorized download| D
    B -->|POST with CSRF token and explicit consent| A[Gemini demo endpoint]
    A --> C[Per-worker Django cache]
    A --> S[Fictional inputs and AI service]
    S --> G[Google Gemini API]
    G --> V[Pydantic and source evidence checks]
    V --> A
```

## Project Structure

```
ai-job-portal-resume-analyzer/
│
├── config/                         # Django project settings
│   ├── settings.py                 # All settings (DB, email, DRF, JWT)
│   ├── urls.py                     # Root URL configuration
│   └── wsgi.py                     # WSGI entry point
│
├── accounts/                       # Authentication & user profiles
│   ├── models.py                   # Custom User + Profile models
│   ├── views.py                    # Register, login, dashboard, profile
│   ├── forms.py                    # RegisterForm, LoginForm, ProfileForm
│   ├── urls.py                     # Web URL routes
│   ├── api_views.py                # DRF views (register, me)
│   ├── api_urls.py                 # /api/auth/ routes
│   ├── serializers.py              # UserSerializer, ProfileSerializer
│   └── admin.py                    # Admin configuration
│
├── jobs/                           # Job posting module
│   ├── models.py                   # Job model
│   ├── views.py                    # List, detail, post, edit, delete
│   ├── forms.py                    # JobForm, JobSearchForm
│   ├── urls.py                     # Web URL routes
│   ├── api_views.py                # DRF ListCreate, RetrieveUpdateDestroy
│   ├── api_urls.py                 # /api/jobs/ routes
│   ├── serializers.py              # JobSerializer
│   ├── admin.py                    # Admin configuration
│   └── management/
│       └── commands/
│           └── seed_data.py        # Demo data seeder command
│
├── applications/                   # Job application module
│   ├── models.py                   # Status, rule-based score and submitted PDF metadata
│   ├── forms.py                    # Resume selection and optional profile update
│   ├── resumes.py                  # PDF validation, scoring and download helpers
│   ├── storage.py                  # Filesystem storage without a public URL
│   ├── views.py                    # Preview, submit, application detail and authorized download
│   ├── urls.py                     # Web URL routes
│   ├── api_views.py                # DRF views
│   ├── api_urls.py                 # /api/applications/ routes
│   ├── serializers.py              # ApplicationSerializer
│   ├── migrations/                 # Includes 0002_application_submitted_resume
│   └── tests.py                    # Resume workflow and privacy tests
│
├── resume_analyzer/                # Rule-based analysis and Gemini demo
│   ├── utils.py                    # PDF extraction, keyword match, resources
│   ├── pdf.py                      # Bounded PDF validation and extraction worker
│   ├── ai_service.py               # Prompt, redaction, provider call, evidence checks
│   ├── ai_schema.py                # Pydantic response models
│   ├── demo_insights.py            # Fictional inputs, cache, cooldown
│   ├── views.py and urls.py        # Analysis pages and demo POST route
│   └── test_*.py                   # AI, endpoint, template, and portal regression tests
│
├── templates/                      # All HTML templates
│   ├── base.html                   # Master layout (navbar, footer)
│   ├── accounts/                   # Login, register, dashboard, profile
│   ├── jobs/                       # Home, list, detail, post job
│   ├── applications/               # Apply, my-applications, applicants
│   └── resume_analyzer/            # Analysis, skill gaps, and AI demo partial
│
├── static/
│   ├── css/style.css               # Custom styles + score circle
│   └── js/
│       ├── application_resume_preview.js
│       ├── main.js
│       └── resume_insights.js
├── scripts/                        # Synthetic Gemini smoke test and Node test suite
├── docs/                           # API reference, study guide, interview preparation
│
├── media/                          # Local profile resumes and photos (ignored)
├── private_resumes/                # Local submitted PDF snapshots (ignored)
├── .env.example                    # Environment variable template
├── .gitignore
├── requirements.txt
├── render.yaml                     # Render deployment config
└── manage.py
```

---

## Database Design

```mermaid
erDiagram
    USER ||--o| PROFILE : has
    USER ||--o{ JOB : posts_as_recruiter
    USER ||--o{ APPLICATION : submits_as_candidate
    JOB ||--o{ APPLICATION : receives
    PROFILE {
        bigint user_id FK
        string resume
    }
    JOB {
        bigint recruiter_id FK
        text required_skills
        boolean is_active
    }
    APPLICATION {
        bigint job_id FK
        bigint applicant_id FK
        float resume_score
        string status
        string submitted_resume
        string submitted_resume_name
    }
```

The database stores file references. Local filesystem storage holds the PDF bytes. The unique applicant/job pair prevents duplicate applications.

### User (Custom — extends AbstractUser)
| Field    | Type       | Notes                        |
|----------|------------|------------------------------|
| email    | EmailField | Unique, used as USERNAME_FIELD|
| username | CharField  | Kept for display              |
| role     | CharField  | `job_seeker` or `recruiter`  |

### Profile (OneToOne → User)
| Field               | Type        | Notes                          |
|---------------------|-------------|--------------------------------|
| user                | OneToOne    | ForeignKey to User             |
| full_name, phone    | CharField   |                                |
| skills              | TextField   | Comma-separated                |
| resume              | FileField   | PDF upload                     |
| profile_picture     | ImageField  |                                |
| company_name        | CharField   | Recruiter only                 |
| experience_years    | IntegerField|                                |

### Job
| Field           | Type        | Notes                          |
|-----------------|-------------|--------------------------------|
| recruiter       | ForeignKey  | → User (role=recruiter)        |
| title, company  | CharField   |                                |
| required_skills | TextField   | Comma-separated                |
| employment_type | CharField   | Choices                        |
| salary_min/max  | IntegerField|                                |
| is_active       | BooleanField|                                |

### Application
| Field          | Type       | Notes                            |
|----------------|------------|----------------------------------|
| job            | ForeignKey | → Job                            |
| applicant      | ForeignKey | → User                           |
| resume_score   | FloatField | 0–100, calculated by keyword matching |
| matched_skills | TextField  | Comma-separated                  |
| missing_skills | TextField  | Comma-separated                  |
| status         | CharField  | applied/reviewed/shortlisted/... |
| applied_at     | DateTimeField | Submission timestamp |
| submitted_resume | FileField | Private application PDF. Older rows might lack a snapshot |
| submitted_resume_name | CharField | Original display filename |
| unique_together| Constraint | (job, applicant) — no duplicates |

---

## Resume Analyzer — How It Works

```
PDF Resume
    │
    ▼
pdfplumber.open(pdf_path)        ← extract raw text from all pages
    │
    ▼
regex keyword matching            ← scan text against 50+ known skills
    │
    ▼
extracted_skills = [python, django, sql, ...]
    │
    ▼
job.get_required_skills_list()   ← e.g. [python, django, sql, javascript]
    │
    ▼
matched  = resume_skills ∩ job_skills   = [python, django, sql]
missing  = job_skills - resume_skills   = [javascript]
    │
    ▼
score = (len(matched) / len(job_skills)) × 100  = 75.0%
    │
    ▼
get_skill_suggestions(missing)   ← return learning resource URLs
```

**Example:**

| Required Skills | Resume Skills | Matched | Missing | Score |
|-----------------|---------------|---------|---------|-------|
| Python, Django, SQL, JavaScript | Python, Django, SQL, HTML | Python, Django, SQL | JavaScript | **75%** |

---

### Gemini resume insights (synthetic development only)

`resume_analyzer.ai_service.generate_resume_insights()` accepts fictional resume and job text with `synthetic_data=True`. One Gemini request returns semantic matches, resume feedback, and prioritized learning recommendations. The service checks the JSON schema and verifies that quoted evidence appears in the supplied text. The rule-based score remains independent.

By default, the service uses the `GEMINI_API_KEY` and `GEMINI_MODEL` from the `.env` beside `manage.py`. This keeps a Windows user-level variable from overriding the local Gemini key. Production mode always reads the key and optional model from the process environment. Set them in the hosting provider's secret settings. Keep the local `.env` out of Git. A missing key leaves the local resume analyzer and portal usable.

The service removes common contact details before sending text, including emails, phone numbers, URLs, and labeled names and addresses. Automatic redaction can miss unlabeled names, companies, locations, unusual formats, and identifying context. Google says unpaid Gemini inputs and outputs may be used to improve products and may be reviewed by people. Real uploads remain disabled while provider terms, consent, and privacy requirements are evaluated. [Gemini API terms for unpaid services](https://aistudio.google.com/docs/terms#data-use-unpaid)

The Django demo endpoint is `POST /resume/insights/<job_id>/`. An authenticated job seeker submits form fields `mode=demo` and `consent=1` with Django's CSRF token after agreeing to send the fictional example to Google Gemini. The job ID must identify an active posting. The service receives only a fixed fictional resume, job description, and skills. The endpoint works without a resume upload.

A successful response has `mode`, `cached`, and `insights` fields. The `insights` object contains `semantic_matching`, `resume_feedback`, and `skill_gap_recommendations`. Application errors include an `error` object with a `code` and a safe `message`. Django handles missing CSRF tokens and unsupported methods with its standard responses. Loading or refreshing the existing analysis page never starts the demo.

The default local-memory cache keeps successful demo results for one hour per user and job. The cache key includes the fictional inputs, configured model, prompt, schema, and result version. Uncached demo requests use a one-minute cooldown across jobs for each user. Cache reuse and cooldowns apply within each Django worker and reset when it restarts. Failed calls never become cached results.

Run the offline tests from the project root with `python manage.py test resume_analyzer.test_ai_service resume_analyzer.test_insights_views`.

## REST API Endpoints

### Authentication
| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/auth/token/` | Obtain JWT access + refresh token |
| POST | `/api/auth/token/refresh/` | Refresh access token |
| POST | `/api/auth/register/` | Register new user |
| GET  | `/api/auth/me/` | Authenticated user's profile |

### Jobs
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/jobs/` | List all active jobs (searchable) |
| POST | `/api/jobs/` | Create a job (recruiter only) |
| GET | `/api/jobs/<id>/` | Job detail |
| PUT/PATCH | `/api/jobs/<id>/` | Update job (owner only) |
| DELETE | `/api/jobs/<id>/` | Delete job (owner only) |

### Applications
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/applications/` | List user's applications |
| POST | `/api/applications/` | Submit an application with `resume_source` set to `existing` or `new` and a PDF upload for `new` |
| GET | `/api/applications/<id>/` | Application detail |
| PATCH | `/api/applications/<id>/` | Update status (recruiter) |

---

## Setup & Installation

### 1. Clone the Repository

```bash
git clone https://github.com/YOUR_USERNAME/ai-job-portal-resume-analyzer.git
cd ai-job-portal-resume-analyzer
```

### 2. Create Virtual Environment

```bash
# Windows
python -m venv venv
venv\Scripts\activate

# macOS / Linux
python3 -m venv venv
source venv/bin/activate
```

### 3. Install Dependencies

```bash
python -m pip install pip==26.3
python -m pip install -r requirements.txt
python -m pip check
```

The release requirements pin the resolved dependencies for Python 3.12, including Django 5.2.20 LTS, DRF 3.18.3, SimpleJWT 5.5.1, django-filter 25.2, PDFPlumber 0.11.11, Pillow 13.0.0, and WhiteNoise 6.12.0. Gunicorn 27.0.1 runs on Linux and is skipped on native Windows. The Gemini demo uses Google Gen AI 3.7.0, Pydantic 2.14.4, and HTTPX2 2.17.2. Django 5.2 receives security updates through April 2028. Keep existing environments separate during upgrades. SQLite needs no additional driver. An existing MySQL deployment needs a compatible `mysqlclient` installed separately. [Django support schedule](https://www.djangoproject.com/download/) · [DRF release notes](https://www.django-rest-framework.org/community/release-notes/) · [Gunicorn](https://pypi.org/project/gunicorn/27.0.1/)

### 4. Configure Environment Variables

Copy `.env.example` to `.env` if `.env` does not already exist, then edit it locally. Set a unique Django `SECRET_KEY`, keep `DEBUG=True` for loopback development, and use SQLite unless you have configured another database. Use the console email backend for local testing. Keep `.env`, the database, and uploaded media out of Git.

For the fictional demo, create or select a key in [Google AI Studio](https://aistudio.google.com/apikey) on a project you control. Paste it into `GEMINI_API_KEY` in the local `.env` and use `GEMINI_MODEL=gemini-3.5-flash-lite`. Local settings read only the file for these variables. The existing smoke script deliberately reads that file as well. Run `python scripts/test_gemini_connection.py` only when you intend to make a live request with fictional data.

### 5. Run Migrations

```bash
python manage.py migrate
```

### 6. Create Admin Superuser

```bash
python manage.py createsuperuser
```

### 7. Seed Demo Data (Optional)

```bash
python manage.py seed_data
```

Use this command only with a disposable local database. The seeder uses reserved fictional email addresses and a known sample password. Production mode rejects the command before it writes records.

---

## Running the Project

```bash
python manage.py runserver 127.0.0.1:8000
```

Open: [http://127.0.0.1:8000/](http://127.0.0.1:8000/)

Admin: [http://127.0.0.1:8000/admin/](http://127.0.0.1:8000/admin/)

Sign in as a job seeker, upload a PDF with a text layer, and select an active job in [Resume Analyzer](http://127.0.0.1:8000/resume/analyze/). The keyword score and learning links appear first. Scroll to **Demo Mode**, read the consent text, and select **Generate AI Insights** only if you intend to send the fictional example to Gemini. Scanned PDFs without a text layer need OCR outside this project.

### Choose and submit a resume

Open an active job, click **Apply for This Job**, and select **Use Existing Resume** or **Upload New Resume**. The existing option is available only when a profile PDF exists. The upload option accepts a readable PDF up to 5 MB. The checkbox **Also make this my profile resume** is separate and starts unchecked. Add an optional cover letter, then click **Submit Application**. The rule-based score uses the submitted PDF, and a later profile update leaves earlier submissions intact.

Before submitting, you can select **Analyze Resume Against Job Description** to preview the same rule-based match, missing skills, and learning resources. Changing the selected PDF or source clears the preview. Previewing creates no application or saved PDF copy. The server recalculates the score from the final selected PDF and current job requirements when you submit.

Profile uploads, application uploads, and resume analysis share the same PDF parser. Use an unencrypted PDF with selectable text, at most 5 MB and 10 pages. The parser checks PDF content, caps extracted text at 100,000 characters, and runs in a short-lived child process with a six-second deadline. Linux adds process CPU and address-space limits. Blank, scanned, password-protected and unreadable documents get a validation message. Existing files receive these checks the next time they are analyzed.

Migration `applications.0002_application_submitted_resume` adds a file reference and original display filename. Older applications remain accessible and show that no resume copy was saved when they were submitted. A configured site must apply the migration before starting the new application code. After approval, back up the database and run `python manage.py migrate applications` in the intended environment.

Set `APPLICATION_RESUME_ROOT` to a writable directory outside `MEDIA_ROOT`. Use durable storage for both the database and the private PDFs when deploying. Do not expose this directory or the `MEDIA_ROOT/resumes/` directory through a static web server. The application download requires the applicant or the recruiter who posted the job, and profile preview requires the signed-in owner. Django’s development media route only serves profile pictures. Files on disk need a retention policy and orphan cleanup if the corresponding records are later removed.

## Automated testing

From the repository root, run these commands in the intended virtual environment. Django test cases use an isolated test database and temporary media. The Gemini tests mock the provider. Node is only needed for the browser-script tests.

```powershell
$env:DB_ENGINE = 'django.db.backends.sqlite3'
$env:DB_NAME = ':memory:'
$env:SECRET_KEY = 'synthetic-local-regression-test-key-only-8471'
python manage.py test
python manage.py check
node --test scripts/test_resume_insights_frontend.cjs scripts/test_application_resume_preview_frontend.cjs
```

Use a dedicated PowerShell window for these environment overrides. For a static-assets rehearsal, run `collectstatic` with `DEBUG=False` and a synthetic deployment environment. Collected assets go to the ignored `staticfiles/` directory.

For manual layout checks, open the results page in responsive DevTools at about 390 px, 768 px, and desktop width. Check for horizontal scrolling, readable evidence cards, and keyboard focus on the consent checkbox and button. Try Generate without consent. To see the network-error state without calling Gemini, put DevTools Network in Offline mode before submitting and restore network access afterward. The automated Node suite uses mock responses for loading, success, cache hits, empty results, and retry handling.

On an active fictional job, select the profile PDF and run the match preview. Switch to a different PDF and re-run it. Verify that the score and skill list belong to the latest choice, the cover letter stays in place, and no application has been created. At each width, check that the resume controls, score and Submit button remain reachable by keyboard. Test submissions and the private download using fictional users in a disposable database.

---

## Deployment on Render

The Render blueprint defines a disposable free-tier demo. It pins Python 3.12.16, turns off automated deployments, installs and checks dependencies, and collects hashed assets for WhiteNoise during build. Startup migrates the disposable SQLite database and runs one Gunicorn worker on `0.0.0.0:$PORT`. This keeps the Gemini cache and cooldown in one process. Public uploads need a tested Linux runtime and hosting controls for request size and abuse. See the [Phase 7 release review](docs/PHASE_7_REVIEW.md) for exact Linux rehearsal commands, audit results, cost estimates and the staging allowlist. [Render blueprint reference](https://render.com/docs/blueprint-spec)

```mermaid
flowchart LR
    Client[Browser] -->|HTTPS| Edge[Render TLS edge]
    Edge --> Web[Gunicorn and Django]
    Web --> Static[WhiteNoise static assets]
    Web --> Database[(SQLite or configured durable database)]
    Web --> Resume[(Protected PDF storage)]
    Web -->|Bounded local PDF parsing| Parser[PDF worker process]
    Web -->|Fictional demo only| Gemini[Google Gemini]
```

### GitHub update after approval

1. Run the Django and Node suites and review `git status --short --branch` and `git diff --check`. Confirm `git check-ignore .env db.sqlite3 media/ private_resumes/` and review the exact staged filenames with `git diff --cached --name-only`. Include application code, migrations, tests, docs and configuration examples. Keep local backups and private files on your machine.
2. Stage reviewed files with `git add -- <reviewed-paths>` and inspect `git diff --cached`. Commit when approved with `git commit -m "feat: add private resume submissions and Gemini demo insights"`.
3. Check `git remote -v`. If there is no remote, create or choose the intended GitHub repository, then run `git remote add origin https://github.com/YOUR_USERNAME/YOUR_REPOSITORY.git`. If it already has history, fetch and inspect it before integrating. Once pushing is approved, run `git push -u origin feature/gemini-resume-insights`, open a pull request into the default branch, review the changes, and merge after checks pass.

### Render rollout after approval

1. Rehearse the pinned release on Linux before public deployment. Follow the [Phase 7 rehearsal](docs/PHASE_7_REVIEW.md#linux-rehearsal), review the vulnerability audit and run the checks against disposable data. [Gunicorn support policy](https://github.com/benoitc/gunicorn/security) · [Render Python configuration](https://render.com/docs/python-version)
2. Choose the free disposable demo or an approved durable deployment. In a free demo, use only fictional accounts and PDFs and expect resets. Keep real data and reusable demo credentials off the service. Free Render web services cannot attach a persistent disk. Free Render Postgres expires after 30 days. [Render free services](https://render.com/docs/free)
3. In Render, connect the approved GitHub branch as a Blueprint, confirm the free plan and auto-deploy setting, and review the service before creating it. Generate a random secret of at least 50 characters in a password manager and paste it directly into the dashboard's requested `SECRET_KEY` field. Production mode uses `DEBUG=False` and the exact `RENDER_EXTERNAL_HOSTNAME` by default. Use explicit `ALLOWED_HOSTS` for approved custom domains and include the Render hostname when serving both. Use `CSRF_TRUSTED_ORIGINS` for the necessary HTTPS origins. Set `GEMINI_API_KEY` only in the secret environment if you choose to enable the fictional demo. Keep console email for the demo. Free web services restrict outbound SMTP. [Render environment variables](https://render.com/docs/environment-variables) · [Blueprint secret prompts](https://render.com/docs/blueprint-spec#prompting-for-secret-values)
4. Confirm the edge redirects HTTP to HTTPS and the app sets secure session and CSRF cookies. The blueprint relies on Render's edge redirect and leaves Django proxy trust off. Verify in hosted staging that the trusted proxy strips and sets `X-Forwarded-Proto` and that clients cannot reach the app directly. Then enable `TRUST_PROXY_HTTPS_HEADER=True` and `SECURE_SSL_REDIRECT=True` together, retest for redirect loops and CSRF, and enable `SECURE_HSTS_SECONDS=300` before extending the duration. Enable subdomain coverage or preload only after separate review. [Render TLS](https://render.com/docs/tls) · [Django proxy setting](https://docs.djangoproject.com/en/5.2/ref/settings/#secure-proxy-ssl-header)
5. For a durable single-instance deployment, obtain approval for a persistent disk and set absolute `DB_NAME`, `MEDIA_ROOT`, and `APPLICATION_RESUME_ROOT` under the mount in separate locations. Run SQLite migrations in a controlled startup or maintenance step where the volume is available. Back up and test restore of both the database and the uploads. For multiple instances, use a durable managed database, an approved Python adapter and private object storage with an authorization-preserving download path. Approve and test both providers before moving any real data. Profile pictures need a separate production serving strategy if they are used. Keep PDF paths out of public static and media routes. [Render disks](https://render.com/docs/disks) · [Render deploy workflow](https://render.com/docs/deploys)
6. Deploy the approved commit manually. Smoke-test static files, sign-in, CSRF, posting, both resume selection paths, score preview, private downloads and the fictional AI panel. For a durable release, repeat after a restart and verify restored backups. Keep the previous deploy and database backup available in case rollback is needed.

## Security, privacy, and limitations

- **Demo boundary.** The authenticated job-seeker POST checks the active job and explicit consent. The provider receives only fictional inputs. The browser sends no resume content and displays generated strings as text. Source files contain placeholders for API keys. Production secrets belong in environment variables.
- **Validation limits.** The AI service redacts common contact information, rejects oversize inputs, validates the JSON schema, and checks quote presence. Unusual identifiers may be missed. A quote can be real and still be interpreted incorrectly. Separating system instructions from documents reduces prompt injection risk, and model output still needs validation. Missing keys, timeouts, invalid responses, and quota errors are returned as controlled errors with safe messages.
- **Provider privacy.** Google’s unpaid-service terms describe use of submitted inputs and outputs for product improvement and possible human review, with regional exceptions and restrictions. Keep the demo fictional. Before making it publicly available, review audience and region eligibility as well as the applicable provider terms. [Gemini API terms](https://aistudio.google.com/docs/terms#unpaid-services)
- **Jobs API privacy.** The public jobs API exposes the recruiter's public ID and username. Inactive detail is restricted to the posting recruiter and staff with job view permission. Detail responses use no-store, and writes remain owner-only.
- **Production security.** Production mode uses a strong process secret, exact hosts and HTTPS CSRF origins, secure cookies, frame denial and content-type protection. Login accepts same-site return destinations. Before public release, rehearse on Linux and verify TLS, proxy trust, file access and storage in staging.
- **Portfolio limits.** Confirm production profile-picture serving and email delivery if needed. The parser limits apply after Django receives the upload, so configure an inbound request-size limit and abuse controls before opening the public upload path. The parser process limits resources and shares the app's OS identity. Hosting real data calls for separate retention, backup, and security decisions.
- **Optional improvements.** A shared cache and quota controls would support multiple workers. An HTTP health check, automated dependency audits, structured operational logs without sensitive content, and backup and restore drills would help when operating a longer-lived portfolio site.
- **Future real-resume AI.** First approve provider terms, processing location, data retention, and production secrets. Then add a feature disabled by default, separate purpose-specific consent, authorized fetches of the candidate’s own resume, private storage, minimal redacted text, and defined deletion and retention behavior for inputs, outputs, and caches. Validate permissions, deletion, and provider failure in staging before rollout. Continue to keep the deterministic score separate.

| Restored view | Template | Access and behavior |
| --- | --- | --- |
| `public_profile_view` | `accounts/public_profile.html` | Displays the username and role. This page omits contact details, profile drafts, and resume links. |
| `application_detail_view` | `applications/application_detail.html` | Displays the submission details and stored rule-based score to the applicant and posting recruiter. The response disables caching. |
| `edit_job_view` | `jobs/edit_job.html` | Reuses the job form. Saving a closed posting returns its owner to My Posted Jobs. |
| `delete_job_view` | `jobs/delete_job_confirm.html` | Displays a confirmation for the owner. Deletion requires a CSRF-protected POST. |
| `my_posted_jobs_view` | `jobs/my_jobs.html` | Lists the signed-in recruiter’s active and closed jobs. |

---

## Interview Q&A

See the [interview preparation guide](docs/INTERVIEW_PREPARATION.md) for project explanations, résumé bullets, file walkthroughs, and questions with answers.

**Q: Why did you use a Custom User model instead of Django's default?**
> Django's default User uses `username` as the primary login field. I replaced it with `email` for a more professional UX. I also added a `role` field to distinguish job seekers from recruiters without a separate model or complex joins. Django documentation recommends doing this at the start of a project because migrating later is very difficult.

**Q: What is the difference between ForeignKey and OneToOneField?**
> A `ForeignKey` allows many applications to link to one job. The profile uses a `OneToOneField`, so a user can have at most one profile. Registration creates that profile.

**Q: How do you prevent duplicate applications?**
> A database uniqueness constraint covers the applicant and job pair. Submission reserves that pair with `get_or_create()` before saving its resume snapshot. A duplicate receives a controlled response.

**Q: How is the match score calculated?**
> The percentage divides unique matched skills by unique required skills and multiplies by 100. Python set operations find the matched and missing skills after normalization.

**Q: How do you extract text from PDF resumes?**
> A bounded parser process uses `pdfplumber` to extract searchable text. The rule-based analyzer uses regular expressions to identify skill keywords in that text.

**Q: Why use Django ORM instead of raw SQL?**
> The ORM provides readable, parameterized queries and migrations. Moving from SQLite to another database also requires a compatible driver, connection settings, and a tested data migration.

**Q: How did you implement role-based access control?**
> Each view checks `request.user.is_recruiter()` or `request.user.is_job_seeker()` (methods on the custom User model). For the REST API, I wrote a custom `IsRecruiterOrReadOnly` permission class extending DRF's `BasePermission`, checking both authentication and role in `has_permission` and `has_object_permission`.

**Q: How do email notifications work?**
> Django's console backend shows messages during development and in the disposable demo configuration. A hosted deployment that sends real notifications needs a compatible email provider. Notification errors are handled separately from application submission and review.

---

## License

This project uses the existing [MIT License](LICENSE).
