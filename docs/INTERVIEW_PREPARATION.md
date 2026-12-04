# AI-Powered Job Portal & Resume Analyzer — Interview Preparation

## Project fundamentals

Applicants often read several postings to work out which skills they already have and what to learn next. Recruiters need one place to list those requirements and track applications. This project puts both workflows in a Django portal with job-seeker and recruiter roles. The portal supports registration, sign-in, profile management, job posting and browsing, applications, recruiter status updates, and email notifications. A separate Gemini demo illustrates what contextual feedback looks like on fictional data.

| Layer | What to say |
| --- | --- |
| Browser | Django templates, HTML, CSS, Bootstrap, and vanilla JavaScript Fetch API |
| Backend | Python 3.12, Django 5.2.20 LTS and MVT, Django REST Framework 3.18.3, SimpleJWT 5.5.1, and crispy forms |
| Data | Django ORM and SQLite locally, with migrations and filesystem media |
| Resume analysis | PDFPlumber 0.11.11, Pillow 13.0.0, regex keyword extraction, and Python set comparisons |
| AI demo | Google Gemini 3.5 Flash-Lite via `google-genai==3.7.0`, HTTPX2 transport, Pydantic response models |
| Operations | `python-decouple`, local-memory cache, WhiteNoise 6.12.0, Gunicorn 27.0.1 on Linux, Render blueprint, and Git |
| Testing | Django’s test client, Python mocks, an isolated SQLite database, and Node’s built-in test runner |

### Architecture and data model

Django’s **model** defines the database structure. The **view** handles the request, applies permissions, and chooses a response. A **template** turns context from a view into HTML. A URL pattern decides which view receives each path. DRF also provides endpoints that serialize application data as JSON.

| Model | Relationships and responsibility |
| --- | --- |
| `User` | Custom email-based login with a job-seeker or recruiter role |
| `Profile` | One-to-one with `User`. Stores skills, resume file reference, and profile information |
| `Job` | Many jobs can belong to one recruiter. Stores description, required skills, and active state |
| `Application` | Links one applicant to one job and enforces one application per pair. Stores status, cover letter, the rule-based match details, and a reference to the private PDF snapshot on new submissions |

**Existing resume flow.** A signed-in job seeker uploads a PDF through their profile. Django stores a file reference. When the user selects an active job, the view reads the resume belonging to their session user and calls PDFPlumber. The analyzer scans extracted text for known keywords, normalizes the skill sets, and computes their intersection and difference. The percentage is `unique matched skills / unique required skills × 100`, rounded to one decimal place. A job requiring Django and Docker yields 50% when Django is the only match. The missing skills map to learning resources. Image-only scans need OCR outside this project.

**Application resume flow.** On the confirmation form, the applicant explicitly chooses the profile PDF or a new PDF. A CSRF-protected Fetch request can preview the rule-based match before submitting. The preview never writes an application or changes the profile. Django validates and scores the final selected PDF again on submission and saves a private snapshot. An optional, separate checkbox updates the profile with its own copy. Only the applicant and the posting recruiter can download the submitted PDF. Earlier applications without a saved snapshot remain accessible.

**Production security.** Public jobs disclose the recruiter's public username and ID. The server filters draft job details by ownership or staff view permission. Resume uploads use a limited parser process so invalid files and timeouts get a controlled validation error. The app checks ownership on each PDF download, and the filesystem path stays private.

**Gemini demo flow.** The browser POSTs consent and demo mode to Django with a CSRF token. Django checks the session, role, active job, cache, and cooldown, then supplies a fixed fictional resume and job description to Gemini. One response contains all three insight categories. Pydantic validates structure, and the service checks that supporting quotes appear in the input and learning gaps refer to genuine job requirements. The browser renders the result as text. The actual uploaded resume stays on the local rule-based path.

**Known limits.** A quotation check proves the words appear in the text. Its interpretation can still be wrong. Redaction can miss identifying context and unusual formats. Prompt injection is addressed with separate system instructions, untrusted document data, an output schema, and local checks. Local-memory caching covers one worker. The release passed the Windows test suites and the pinned dependency audit. I would still rehearse Gunicorn and the PDF worker on Linux, verify the hosting proxy and request limits, and choose durable private media before storing real data. The [README diagrams](../README.md#system-architecture) show the request flows. The [Phase 7 review](PHASE_7_REVIEW.md) records the release checks and rehearsal.

## Interview scripts

### 30-second introduction

I built a Django job portal for applicants and recruiters. Applicants upload a PDF, browse jobs, and see a rule-based score based on the job’s required skills. I also integrated Google Gemini into a separate opt-in demo that compares a fictional resume and job description, shows supporting quotes, and recommends what to improve or learn. I handled CSRF, validation, caching, and provider failures, and tested the integration with mocked responses.

### One-minute HR explanation

I picked this project because job descriptions are often long and applicants need a clear idea of which skills they should learn. I built two workflows. Applicants can browse postings, upload resumes, and see their match and missing skills. Recruiters can post jobs and track applications. The resume score comes from a deterministic keyword comparison, which makes it easy to explain. I added a fictional Gemini demo to show what contextual feedback can look like. It requires consent and keeps actual applicant documents out of the AI request. The project gave me practice connecting a browser, Django, a database, and an external API while handling failure and privacy boundaries.

### Two-minute technical explanation

The browser uses Django templates and Bootstrap. Web views use session authentication, and REST endpoints also support JWT through SimpleJWT. My custom user has a role, the profile links one-to-one to the user, and applications link candidates to jobs. On the application form, the candidate picks a profile PDF or uploads a new one. PDFPlumber extracts text, and Python set operations compare detected skills with the job’s unique requirements. The candidate can preview and repeat that comparison before submitting. Django scores the final selection again and saves a private copy for the application so a later profile update cannot replace it.

I added a separate POST endpoint for Gemini. JavaScript sends the demo mode, consent, and CSRF token using Fetch. The view checks the signed-in role and active job, then checks an in-memory result cache and a per-user cooldown. The service sends only server-owned fictional text using the official Google SDK. System instructions tell the model to treat document text as data. The response schema asks Gemini for semantic matches, feedback, and learning suggestions in one JSON response. Pydantic checks the shape and types, and the service checks quotations against the inputs. The browser uses `textContent` for model-generated strings. Timeout, quota, and validation failures produce safe messages, and the rule-based analyzer remains usable. Tests cover the service, the endpoint, and the frontend without contacting Gemini.

### Five-minute walkthrough

1. **Problem and roles, 45 seconds.** Show the site and explain how a candidate sees the requirements and a recruiter tracks applications. Point out session login and the role-specific dashboards.
2. **Database, 45 seconds.** Open `accounts/models.py`, `jobs/models.py`, and `applications/models.py`. Explain the one-to-one profile, recruiter foreign key, and unique applicant/job pair. Show that application scores are stored for the workflow.
3. **Rule-based path, 60 seconds.** Select the profile PDF and preview the match for a job requiring Django and Docker. Change the selection to show that the old preview clears and can be rerun. Explain PDF text extraction, the set-based formula, and the learning link. Trace the final submission to the private snapshot and explain why only the candidate and posting recruiter can download it.
4. **Gemini demo, 75 seconds.** Show the consent form then trace the `fetch` POST to `generate_resume_insights_view`. Explain why the server controls the fictional inputs. Describe the single structured request, Pydantic shape checks, quote checks, and how matched, partial, and missing differ. Point out that no AI percentage is produced.
5. **Reliability and privacy, 45 seconds.** Show the one-hour cache and per-worker cooldown. Explain why failures are not cached as success, how retry messages work, and why personal documents are excluded on the free tier.
6. **Testing and deployment, 30 seconds.** Show the Django and Node test commands and the Render blueprint. Explain why temporary SQLite is useful for tests, and why durable database and media storage, validated access control, and supported dependencies matter before a public release.

## Résumé and portfolio wording

- Built a role-based Django job portal with recruiter job posting, candidate applications, SQLite-backed models, and Django REST Framework endpoints with JWT authentication.
- Built a PDFPlumber resume-matching workflow with skill scores, gaps, and learning links, plus resume selection, repeatable previews, and access-controlled PDF snapshots per application.
- Integrated Google Gemini into a consent-based fictional resume demo with Pydantic JSON validation, source-evidence checks, CSRF protection, caching, and mocked backend and frontend tests.

**GitHub description.** Django job portal with role-based workflows, PDF skill matching, pre-application resume previews, private PDF submissions, and a consent-gated Gemini demo on fictional resumes.

**Portfolio description.** A full-stack Django project that helps candidates compare uploaded PDF resumes with job requirements and lets recruiters manage postings and applications. It includes a fictional-data Gemini demo for contextual matching, evidence, feedback, and learning recommendations. The demo emphasizes request validation, privacy, and error handling.

## 50 technical questions and answers

1. **What problem does the project solve?** It helps candidates understand a posting’s skill requirements and gives recruiters a workflow for jobs and applications.
2. **Why Django?** The ORM, templates, sessions, forms, and admin give this application a cohesive stack.
3. **What does MVT mean?** Model stores data, view handles the request, and template renders HTML.
4. **What does the URL configuration do?** It maps a request path to a view and converts path parameters such as an integer job ID.
5. **Why use Django URL reversing?** The template refers to a route by name, so a path change can be handled in the URL configuration.
6. **Why use a custom user?** The portal needs email-based login and different capabilities for job seekers and recruiters.
7. **What is a one-to-one relation?** One profile can belong to one user, and a user can have at most one profile.
8. **Where are foreign keys used?** A job points to a recruiter, and an application points to its job and applicant.
9. **How are duplicate applications prevented?** The view checks for an existing application and the database has a unique applicant/job pair.
10. **What is the ORM?** It translates model and queryset operations into database queries using bound parameters.
11. **What is a migration?** A versioned operation that applies schema changes to a target database.
12. **Why use SQLite locally?** It needs no separate service and works with Django’s tests and a small local site.
13. **How is a resume uploaded?** The signed-in job seeker submits a multipart profile form. Django saves the file and records its path on the profile.
14. **What does PDFPlumber do?** It extracts text from the PDF pages. An image-only page generally needs OCR.
15. **How does keyword extraction work?** The code scans normalized text for known skills using regular expressions and deduplicates matches.
16. **How do you calculate the percentage?** Divide the number of distinct matched skills by the number of distinct required skills and multiply by 100. Empty requirements produce zero.
17. **How do you identify missing skills?** Take the set of required skills minus the set found in the resume.
18. **How are learning resources chosen?** Known skills map to predefined links. Other skills get a learning-search link.
19. **What is an LLM?** A model trained on large amounts of text or other data that can predict and generate tokens based on an input.
20. **What is inference?** Running an existing trained model to generate output for a new prompt.
21. **What is Gemini in this app?** Google’s hosted model accessed through the Gemini Developer API.
22. **Why 3.5 Flash-Lite?** It supports structured output and has a free-tier option suitable for short fictional tests.
23. **How is the API key used?** The backend reads the selected secret source and passes the key to the SDK for authentication and project quota tracking.
24. **What is prompt engineering?** Designing instructions, input boundaries, and expected output so the model has a clear task.
25. **What are system instructions?** They are instructions sent separately from the resume and job data. They tell the model how to treat that data.
26. **What is semantic matching?** It compares meanings and context. The demo can distinguish limited evidence of SQL use from evidence of SQL optimization.
27. **What is structured JSON output?** The request asks Gemini to return named fields and arrays that follow a schema.
28. **Why use Pydantic?** It rejects malformed, unexpected, or wrongly typed responses before the application uses them.
29. **What is an LLM hallucination?** A plausible-looking claim with no supporting input. The project asks for quotes and checks them against the source.
30. **How do you validate evidence?** Resume quotes must occur in the sanitized resume, and job requirements must be grounded in the supplied skills or job text.
31. **What is prompt injection?** A document can contain text that tries to direct the model. We label documents as untrusted, supply a separate system instruction, and validate the result locally.
32. **How do you redact personal data?** Patterns remove common contact data. Rare formats and identifying context may remain, which is one reason real resumes stay local.
33. **What happens when Gemini times out?** The SDK attempt is bounded. The view returns a safe timeout response and leaves the rule-based engine usable.
34. **What is HTTP 429?** It means a request limit was reached. The app distinguishes its local cooldown from a provider quota error.
35. **How are duplicate AI requests handled?** A successful result is reused for an hour. An atomic cache insertion controls the one-minute per-user cooldown within one worker.
36. **What is a cache key?** An identifier built from the authenticated user, job, fictional inputs, model, and response contract, so changes select a different result.
37. **What is the free-tier privacy concern?** Google’s unpaid-service terms describe potential product-improvement use and human review. The demo sends fictional data only.
38. **How do authentication and authorization differ?** Authentication identifies the user. Authorization checks their role and whether they can act on the resource.
39. **How does session authentication work?** The browser sends a session cookie and Django resolves it to the signed-in user on the server.
40. **How does JWT differ?** An API client presents a bearer token, which the backend verifies before handling protected requests.
41. **What does CSRF protect?** It stops a third-party page from using a signed-in user’s browser session to submit a protected request.
42. **Why POST for Gemini?** It may perform an external call and use quota. A GET or page refresh should not generate insights.
43. **Which status codes are useful here?** `400` invalid fields or missing consent, `401` sign-in required, `403` forbidden, `404` job missing, `429` limited, `502` invalid upstream response, `503` unavailable, and `504` timeout.
44. **How do Fetch and AJAX fit together?** Fetch is the browser API I used to update part of the page asynchronously without a full reload.
45. **What is DOM manipulation?** JavaScript creates or changes page elements, such as adding a matched-skill card after a successful response.
46. **How do you prevent XSS from AI output?** Generated content goes through `textContent` so the browser treats it as text.
47. **How is the demo responsive?** Bootstrap columns stack at smaller widths and the text wraps inside cards.
48. **What is the difference between unit, integration, and regression tests?** Unit tests exercise a small component, integration tests verify interactions, and regression tests pin expected behavior that a change could break.
49. **Why mock Gemini?** Tests can reproduce quotas, timeouts, and invalid output without using network access, sending personal data, or consuming provider quota.
50. **Why use a feature branch and pinned dependencies?** The branch isolates changes for review. Pins let another environment install the same direct versions and make differences easier to diagnose.

## Ten challenging follow-up questions

1. **Can real evidence still support a misleading match?** Yes. Quote existence and type checks reduce errors but cannot prove the interpretation. I would add human-reviewed evaluation examples before relying on the model’s classifications.
2. **How would you support multiple Gunicorn workers?** Put the cache and cooldown keys in a shared backend with atomic operations, then add app-wide quota controls and verify concurrent behavior across workers.
3. **What if two submissions arrive together or the preview is stale?** The database constrains each applicant/job pair and Django reserves it with `get_or_create()` before storing the snapshot. The browser clears the preview when the selection changes and ignores an older delayed result. The server scores the final PDF again using the current job requirements. A temporary database-lock error still uses the retry path.
4. **Why keep AI output out of the match percentage?** The keyword score is deterministic and reproducible, while semantic output has uncertainty and a different input in demo mode. Combining them would misrepresent the score.
5. **What if the PDF extractor returns empty text?** A scanned, damaged, or image-only document can produce no skills. A future version could detect that condition clearly and use an approved OCR step.
6. **How would you add real-document Gemini processing?** First review provider terms and retention. Then add explicit purpose-specific consent, server-side ownership checks, data minimization, private storage, deletion rules, and a disabled-by-default rollout.
7. **How does a cooldown differ from a result cache?** Cache identity decides whether a specific result is reusable. The cooldown controls how often a user can start a new request, including after a failure.
8. **How would you diagnose a release that worked locally but failed on Render?** Match Python and dependencies in a clean Linux environment, verify environment variables, migrate a disposable database, collect static assets, and inspect Gunicorn and platform logs without exposing secrets.
9. **How would you store uploads in production?** Use durable, private storage and authorize each download, with short-lived links or a server download handler. Database persistence does not preserve the PDF files.
10. **What practical challenges did you solve during this upgrade?** I made the intended local Gemini key take precedence over an inherited Windows variable, checked structured output against source text, kept AI failures out of the rule-based path, and tested deployment-style static serving with `DEBUG=False`.

## Files to study before an interview

| File | Focus |
| --- | --- |
| `accounts/models.py`, `accounts/views.py` | `User`, `Profile`, registration, session login, and role dashboards |
| `jobs/models.py`, `jobs/views.py` | `Job`, `get_required_skills_list()`, posting, listing, and recruiter ownership |
| `applications/models.py`, `applications/views.py`, `applications/resumes.py` | `Application`, uniqueness, `apply_to_job_view()`, private resume snapshots and download authorization, score persistence, and notification |
| `applications/forms.py`, `applications/storage.py`, `static/js/application_resume_preview.js` | Profile-or-upload selection, preview invalidation, and filesystem storage with no public URL |
| `resume_analyzer/pdf.py`, `resume_analyzer/utils.py` | Bounded parsing, `extract_text_from_pdf()`, `extract_skills_from_resume()`, and `calculate_match_score()` |
| `resume_analyzer/views.py`, `resume_analyzer/urls.py` | `generate_resume_insights_view()`, `analyze_resume_view()`, consent, authentication, and response codes |
| `resume_analyzer/demo_insights.py` | `get_demo_insights()`, fixed inputs, cache identity, and cooldown |
| `resume_analyzer/ai_service.py`, `resume_analyzer/ai_schema.py` | `generate_resume_insights()`, redaction, system prompt, evidence validation, and response types |
| `templates/resume_analyzer/_ai_insights.html`, `static/js/resume_insights.js` | CSRF form, `fetch`, rendering, loading, and error recovery |
| `resume_analyzer/test_*.py`, `scripts/test_resume_insights_frontend.cjs` | Mocking, endpoint and template tests, real PDF fixture, and client behavior |
| `config/settings.py`, `requirements.txt`, `render.yaml` | Environment variables, dependency drift, static files, WSGI, and deployment configuration |
