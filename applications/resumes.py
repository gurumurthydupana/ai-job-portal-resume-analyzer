from dataclasses import dataclass
from uuid import uuid4

from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.db import transaction
from django.http import FileResponse, Http404

from accounts.models import Profile
from resume_analyzer.pdf import InvalidResume, read_resume, resume_filename
from resume_analyzer.utils import extract_skills_from_text, summarize_resume_match

from .models import Application


@dataclass(frozen=True)
class PreparedResume:
    filename: str
    content: bytes
    text: str


def prepare_resume(file):
    filename = resume_filename(file.name)
    if not filename.lower().endswith('.pdf'):
        raise ValidationError('Select a PDF resume.')
    try:
        content, text = read_resume(file)
    except InvalidResume as exc:
        raise ValidationError(str(exc)) from exc
    return PreparedResume(filename, content, text)


def analyze_selected_resume(resume, job):
    return summarize_resume_match(extract_skills_from_text(resume.text), job.get_required_skills_list())


def submit_application(*, applicant, job, resume, cover_letter, update_profile):
    """Reserve the unique application, then store independent copies of its PDF."""
    analysis = analyze_selected_resume(resume, job)
    written = []
    try:
        with transaction.atomic():
            application, created = Application.objects.get_or_create(
                applicant=applicant, job=job,
                defaults={
                    'cover_letter': cover_letter, 'resume_score': analysis['score'],
                    'matched_skills': ', '.join(analysis['matched_skills']),
                    'missing_skills': ', '.join(analysis['missing_skills']),
                },
            )
            if not created:
                return application, False

            snapshot = application.submitted_resume
            snapshot.save(f'{uuid4().hex}.pdf', ContentFile(resume.content), save=False)
            written.append((snapshot.storage, snapshot.name))
            application.submitted_resume_name = resume.filename
            application.save(update_fields=['submitted_resume', 'submitted_resume_name'])

            if update_profile:
                profile, _ = Profile.objects.select_for_update().get_or_create(user=applicant)
                profile.resume.save(resume.filename, ContentFile(resume.content), save=False)
                written.append((profile.resume.storage, profile.resume.name))
                profile.save(update_fields=['resume'])
    except Exception:
        # Storage writes are independent of database rollback. Remove only the new files.
        for storage, name in reversed(written):
            storage.delete(name)
        raise
    return application, True


def private_pdf_response(file, filename, *, download):
    try:
        stream = file.storage.open(file.name, 'rb')
    except (FileNotFoundError, ValueError) as exc:
        raise Http404('Resume unavailable.') from exc
    try:
        valid_header = stream.read(5) == b'%PDF-'
        stream.seek(0)
    except (OSError, ValueError):
        stream.close()
        raise Http404('Resume unavailable.') from None
    if not valid_header:
        stream.close()
        raise Http404('Resume unavailable.')
    response = FileResponse(stream, content_type='application/pdf', as_attachment=download, filename=filename)
    response['X-Content-Type-Options'] = 'nosniff'
    response['Content-Security-Policy'] = 'sandbox'
    return response
