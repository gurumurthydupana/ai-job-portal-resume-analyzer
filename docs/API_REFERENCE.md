# REST API Reference — AI Job Portal

Base URL (local): `http://127.0.0.1:8000`

---

## Authentication

Protected REST endpoints support `Authorization: Bearer <access_token>`. Browser session authentication also works with Django CSRF protection on writes.

### POST `/api/auth/token/`
Obtain JWT tokens.
```json
Request:  { "email": "user@example.com", "password": "password123" }
Response: { "access": "eyJ...", "refresh": "eyJ..." }
```

### POST `/api/auth/token/refresh/`
Refresh access token.
```json
Request:  { "refresh": "eyJ..." }
Response: { "access": "eyJ..." }
```

### POST `/api/auth/register/`
Register new user.
```json
Request:  { "username": "johndoe", "email": "john@example.com", "password": "sample-password-123", "password2": "sample-password-123", "role": "job_seeker" }
Response: { "id": 1, "username": "johndoe", "email": "john@example.com", "role": "job_seeker" }
```

### GET `/api/auth/me/`
Get current user profile. **Auth required.**
```json
Response: {
  "user": { "id": 1, "email": "john@example.com", "role": "job_seeker" },
  "profile": { "full_name": "John Doe", "skills": "Python, Django", "experience_years": 2 }
}
```

---

## Jobs

### GET `/api/jobs/`
List all active jobs. Supports `?search=python` query param.
```json
Response: {
  "count": 10,
  "results": [
    {
      "id": 1,
      "recruiter": {"id": 3, "username": "fictional_recruiter"},
      "title": "Senior Django Developer",
      "company": "TechCorp",
      "location": "Bangalore",
      "required_skills": "Python, Django, SQL",
      "required_skills_list": ["Python", "Django", "SQL"],
      "salary_display": "₹12,00,000 – ₹18,00,000 per year",
      "employment_type": "full_time",
      "total_applications": 5,
      "created_at": "2024-01-15T10:30:00Z"
    }
  ]
}
```

### POST `/api/jobs/`
Create job. **Recruiter auth required.**
```json
Request: {
  "title": "Backend Developer",
  "company": "MyCompany",
  "location": "Remote",
  "description": "We need a Django expert...",
  "required_skills": "Python, Django, PostgreSQL",
  "employment_type": "full_time",
  "experience_level": "mid"
}
```

### GET `/api/jobs/<id>/`
Active job detail is public. Inactive job detail is visible to the posting recruiter and staff with the `jobs.view_job` permission. Other callers receive `404`. The recruiter object exposes the public ID and username. Detail responses use `Cache-Control: no-store`.

### GET `/api/jobs/my-jobs/`

Lists postings belonging to the signed-in account, including inactive jobs. The public list always contains active jobs only.

### PUT `/api/jobs/<id>/`
Update job. **Owner recruiter only.**

### DELETE `/api/jobs/<id>/`
Delete job. **Owner recruiter only.**

---

## Applications

### GET `/api/applications/`
List applications. Job seekers see their own; recruiters see applications for their jobs. **Auth required.**

### POST `/api/applications/`
Submit an application as an authenticated job seeker. To submit the current profile PDF, send:
```json
{"job_id": 1, "resume_source": "existing", "cover_letter": "I am interested in this role."}
```

For a new PDF, use `multipart/form-data` with `job_id`, `resume_source=new`, and `resume`. Upload a readable, unencrypted PDF with selectable text, up to 5 MB and 10 pages. Include `update_profile_resume=true` to also update the profile. `cover_letter` is optional. A successful submission returns `201` with the saved application and its rule-based score. A duplicate returns `409`. The PDF and file path are kept out of the API response.

### GET `/api/applications/<id>/`
Application detail. **Auth required (applicant or job's recruiter).**

### PATCH `/api/applications/<id>/`
Update status. **Only the recruiter who posted the job can update it.** The application's applicant and job are fixed.
```json
Request:  { "status": "shortlisted" }
```

The web download route is `GET /applications/<id>/resume/`. It requires a signed-in browser session belonging to the applicant or the posting recruiter. Older records without a snapshot do not fall back to the applicant’s current profile PDF.

### POST `/applications/apply/<job_id>/analyze/`

Preview the rule-based match before submitting. This browser endpoint requires a signed-in job seeker, a job that is still active, and a valid Django CSRF token. Send `resume_source=existing` for the signed-in user’s profile resume, or send `resume_source=new` and the `resume` file as `multipart/form-data`. The PDF limit is 5 MB.

The JSON response contains `score`, `total_required`, `total_matched`, `matched_skills`, `missing_skills`, `skill_suggestions`, and `improvement_suggestions`. The preview never saves an application or changes the profile. The submission endpoint computes the score again from the final PDF and the job’s current requirements.
