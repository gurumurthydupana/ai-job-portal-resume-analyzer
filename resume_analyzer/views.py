from django.shortcuts import render, get_object_or_404, redirect
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.http import JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_POST

from jobs.models import Job
from .pdf import InvalidResume
from .utils import analyze_resume_for_job, extract_skills_from_resume, get_skill_suggestions


AI_ERRORS = {
    'missing_api_key': (503, 'The AI demo is temporarily unavailable.'),
    'invalid_api_key': (503, 'The AI demo is temporarily unavailable.'),
    'invalid_model': (503, 'The AI demo is temporarily unavailable.'),
    'network_error': (503, 'The AI demo could not reach Gemini. Please try again later.'),
    'timeout': (504, 'The AI demo took too long. Please try again later.'),
    'rate_limit': (429, 'Gemini has reached its usage limit. Please try again later.'),
    'empty_response': (502, 'Gemini returned no demo insights. Please try again later.'),
    'invalid_response': (502, 'Gemini returned unusable demo insights. Please try again later.'),
    'api_error': (502, 'Gemini could not complete the demo. Please try again later.'),
    'unexpected_error': (503, 'The AI demo is temporarily unavailable.'),
}


def _insights_error(code, message, status):
    return JsonResponse({'error': {'code': code, 'message': message}}, status=status)


@never_cache
@require_POST
def generate_resume_insights_view(request, job_id):
    """Generate fictional Gemini insights after a job seeker explicitly consents."""
    if not request.user.is_authenticated:
        return _insights_error('authentication_required', 'Sign in to use the AI demo.', 401)
    if not request.user.is_job_seeker():
        return _insights_error('job_seeker_required', 'The AI demo is available to job seekers only.', 403)
    if not Job.objects.filter(pk=job_id, is_active=True).exists():
        return _insights_error('job_not_found', 'This job is unavailable.', 404)
    if request.POST.getlist('mode') != ['demo']:
        return _insights_error('demo_only', 'The AI demo uses fictional data only.', 400)
    if request.FILES or request.POST.keys() - {'mode', 'consent', 'csrfmiddlewaretoken'}:
        return _insights_error('invalid_input', 'The AI demo accepts only its mode and consent fields.', 400)
    if request.POST.getlist('consent') != ['1']:
        return _insights_error('consent_required', 'Consent is required to send the fictional demo to Gemini.', 400)

    # Load the AI integration only for an authorized, consented demo request.
    from .ai_service import ResumeAIError
    from .demo_insights import DemoRequestLimited, REQUEST_COOLDOWN, get_demo_insights

    try:
        insights, cached = get_demo_insights(request.user.pk, job_id)
    except DemoRequestLimited:
        response = _insights_error('demo_cooldown', 'A demo request was started recently. Please try again shortly.', 429)
        response['Retry-After'] = str(REQUEST_COOLDOWN)
        return response
    except ResumeAIError as exc:
        code = exc.code if exc.code in AI_ERRORS else 'unexpected_error'
        status, message = AI_ERRORS[code]
        return _insights_error(code, message, status)
    except Exception:
        status, message = AI_ERRORS['unexpected_error']
        return _insights_error('unexpected_error', message, status)
    return JsonResponse({'mode': 'demo', 'cached': cached, 'insights': insights})


@login_required
@ensure_csrf_cookie
def analyze_resume_view(request, job_id=None):
    """
    Analyze the logged-in user's resume against a specific job's requirements.
    If no job_id, show general resume skill analysis.
    """
    if not request.user.is_job_seeker():
        messages.error(request, "Resume analysis is only available for job seekers.")
        return redirect('dashboard')

    profile = getattr(request.user, 'profile', None)
    job = None
    analysis_result = None

    if job_id:
        job = get_object_or_404(Job, id=job_id, is_active=True)

    if request.method == 'POST' or job_id:
        if not profile or not profile.resume:
            messages.warning(
                request,
                "Please upload your resume in your profile first before analyzing."
            )
            return redirect('edit_profile')

        try:
            job_skills = job.get_required_skills_list() if job else []

            if job:
                analysis_result = analyze_resume_for_job(profile.resume.path, job_skills)
            else:
                # General analysis — just extract skills
                extracted = extract_skills_from_resume(profile.resume.path)
                analysis_result = {
                    'extracted_skills': extracted,
                    'score': None,
                    'matched_skills': [],
                    'missing_skills': [],
                    'skill_suggestions': [],
                    'total_required': 0,
                    'total_matched': len(extracted),
                }

        except InvalidResume as exc:
            messages.error(request, str(exc))
        except Exception:
            messages.error(request, "Could not analyze your resume. Check that it is a readable PDF.")

    jobs_list = Job.objects.filter(is_active=True).order_by('-created_at')[:10]

    return render(request, 'resume_analyzer/analyze.html', {
        'profile': profile,
        'job': job,
        'analysis': analysis_result,
        'jobs_list': jobs_list,
    })


@login_required
def skill_gap_view(request):
    """
    Show the user's profile skills vs. skills in demand across all active jobs.
    Gives a broader skill gap analysis.
    """
    profile = getattr(request.user, 'profile', None)
    user_skills = set(profile.get_skills_list()) if profile else set()

    # Aggregate all required skills from active jobs
    all_jobs = Job.objects.filter(is_active=True)
    skill_frequency = {}
    for job in all_jobs:
        for skill in job.get_required_skills_list():
            skill_lower = skill.lower()
            skill_frequency[skill_lower] = skill_frequency.get(skill_lower, 0) + 1

    # Sort by demand
    sorted_skills = sorted(skill_frequency.items(), key=lambda x: x[1], reverse=True)

    # Top 20 in-demand skills
    top_skills = sorted_skills[:20]
    user_skills_lower = {s.lower() for s in user_skills}

    skill_data = []
    for skill, count in top_skills:
        skill_data.append({
            'skill': skill,
            'demand_count': count,
            'you_have_it': skill in user_skills_lower,
        })

    suggestions = get_skill_suggestions([
        item['skill'] for item in skill_data if not item['you_have_it']
    ][:5])

    return render(request, 'resume_analyzer/skill_gap.html', {
        'skill_data': skill_data,
        'suggestions': suggestions,
        'profile': profile,
    })
