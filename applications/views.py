from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.core.mail import send_mail
from django.conf import settings
from django.db import DatabaseError
from django.http import Http404, JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods, require_POST, require_safe

from .forms import ApplicationForm, ResumeSelectionForm
from .models import Application
from .resumes import analyze_selected_resume, private_pdf_response, submit_application
from jobs.models import Job


@login_required
@require_http_methods(['GET', 'POST'])
def apply_to_job_view(request, job_id):
    """Show the resume choice and save only an explicit, valid application."""
    if not request.user.is_job_seeker():
        messages.error(request, "Only job seekers can apply.")
        return redirect('job_detail', job_id=job_id)

    job = get_object_or_404(Job, id=job_id, is_active=True)
    existing = Application.objects.filter(job=job, applicant=request.user).first()
    if existing:
        messages.warning(request, "You have already applied for this job.")
        return redirect('application_detail', application_id=existing.id)

    form = ApplicationForm(
        request.POST if request.method == 'POST' else None,
        request.FILES if request.method == 'POST' else None,
        profile=getattr(request.user, 'profile', None),
    )
    if request.method == 'POST' and form.is_valid():
        try:
            application, created = submit_application(
                applicant=request.user, job=job, resume=form.cleaned_data['prepared_resume'],
                cover_letter=form.cleaned_data['cover_letter'], update_profile=form.cleaned_data['update_profile_resume'],
            )
        except (DatabaseError, OSError):
            form.add_error(None, 'The application could not be saved. Please try again.')
        else:
            if created:
                _notify_new_application(application, request.user, job)
                messages.success(request, f"Successfully applied for '{job.title}'! Match score: {application.resume_score:.1f}%")
            else:
                messages.warning(request, "You have already applied for this job.")
            return redirect('application_detail', application_id=application.id)

    return render(request, 'applications/apply.html', {'job': job, 'form': form})


@never_cache
@require_POST
def preview_resume_match_view(request, job_id):
    """Analyze the selected PDF locally without saving an application or resume."""
    if not request.user.is_authenticated:
        return JsonResponse({'error': 'Sign in as a job seeker to analyze a resume.'}, status=401)
    if not request.user.is_job_seeker():
        return JsonResponse({'error': 'Only job seekers can analyze an application resume.'}, status=403)
    job = Job.objects.filter(pk=job_id, is_active=True).first()
    if job is None:
        return JsonResponse({'error': 'This job is no longer available.'}, status=404)

    form = ResumeSelectionForm(request.POST, request.FILES, profile=getattr(request.user, 'profile', None))
    if not form.is_valid():
        return JsonResponse({'errors': form.errors.get_json_data()}, status=400)

    analysis = analyze_selected_resume(form.cleaned_data['prepared_resume'], job)
    analysis.pop('extracted_skills')
    analysis['improvement_suggestions'] = [
        f'If you have used {skill}, add a specific project or work example. If it is new to you, build a practice project before listing it.'
        for skill in analysis['missing_skills']
    ]
    return JsonResponse(analysis)


def _notify_new_application(application, applicant, job):
    try:
        send_mail(
            subject=f"New Application: {job.title}",
            message=(
                f"Hello {job.recruiter.username},\n\n"
                f"{applicant.get_full_name() or applicant.username} has applied for '{job.title}'.\n\n"
                f"Resume Match Score: {application.resume_score:.1f}%\n\n"
                "Login to the portal to review the application."
            ),
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[job.recruiter.email],
            fail_silently=True,
        )
    except Exception:
        pass  # Do not block a saved application if delivery fails.


@login_required
@never_cache
def application_detail_view(request, application_id):
    """View a single application's details."""
    application = get_object_or_404(Application, id=application_id)

    # Only the applicant or the job's recruiter can view
    if request.user != application.applicant and request.user != application.job.recruiter:
        messages.error(request, "You don't have permission to view this application.")
        return redirect('dashboard')

    return render(request, 'applications/application_detail.html', {'application': application})


@login_required
@never_cache
@require_safe
def submitted_resume_view(request, application_id):
    application = get_object_or_404(Application.objects.select_related('job'), id=application_id)
    if request.user.pk not in (application.applicant_id, application.job.recruiter_id) or not application.submitted_resume:
        raise Http404('Resume unavailable.')
    return private_pdf_response(application.submitted_resume, application.submitted_resume_name, download=True)


@login_required
def my_applications_view(request):
    """Job seeker's application history with status tracking."""
    if not request.user.is_job_seeker():
        return redirect('dashboard')

    applications = Application.objects.filter(
        applicant=request.user
    ).select_related('job').order_by('-applied_at')

    status_filter = request.GET.get('status', '')
    if status_filter:
        applications = applications.filter(status=status_filter)

    return render(request, 'applications/my_applications.html', {
        'applications': applications,
        'status_filter': status_filter,
        'status_choices': Application.STATUS_CHOICES,
    })


@login_required
def job_applicants_view(request, job_id):
    """Recruiter views all applicants for a job, sorted by match score."""
    job = get_object_or_404(Job, id=job_id, recruiter=request.user)
    applications = Application.objects.filter(job=job).select_related(
        'applicant', 'applicant__profile'
    ).order_by('-resume_score')

    return render(request, 'applications/job_applicants.html', {
        'job': job,
        'applications': applications,
    })


@login_required
def update_application_status_view(request, application_id):
    """
    Recruiter updates application status.
    Sends email notification to candidate.
    """
    application = get_object_or_404(Application, id=application_id)

    if request.user != application.job.recruiter:
        messages.error(request, "Only the job recruiter can update application status.")
        return redirect('dashboard')

    if request.method == 'POST':
        new_status = request.POST.get('status')
        notes = request.POST.get('recruiter_notes', '')

        if new_status in dict(Application.STATUS_CHOICES):
            old_status = application.status
            application.status = new_status
            application.recruiter_notes = notes
            application.save()

            # Notify candidate
            try:
                send_mail(
                    subject=f"Application Update: {application.job.title}",
                    message=(
                        f"Hello {application.applicant.username},\n\n"
                        f"Your application for '{application.job.title}' at {application.job.company} "
                        f"has been updated.\n\nNew Status: {application.get_status_display()}\n\n"
                        f"Recruiter Notes: {notes or 'None'}\n\n"
                        f"Login to view your application dashboard."
                    ),
                    from_email=settings.DEFAULT_FROM_EMAIL,
                    recipient_list=[application.applicant.email],
                    fail_silently=True,
                )
            except Exception:
                pass

            messages.success(request, f"Status updated to '{application.get_status_display()}'.")

    return redirect('job_applicants', job_id=application.job.id)
