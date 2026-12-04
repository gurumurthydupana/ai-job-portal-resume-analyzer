from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.models import Profile
from applications.models import Application
from jobs.models import Job

from .utils import extract_text_from_pdf


def fictional_pdf(text='Built a Python and Django library catalog.'):
    """Build a one-page PDF with a text layer, without an extra PDF writer."""
    stream = f'BT /F1 12 Tf 30 100 Td ({text}) Tj ET'.encode('ascii')
    objects = (
        b'<< /Type /Catalog /Pages 2 0 R >>',
        b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
        b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 400 200] /Contents 4 0 R '
        b'/Resources << /Font << /F1 5 0 R >> >> >>',
        b'<< /Length %d >>\nstream\n' % len(stream) + stream + b'\nendstream',
        b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>',
    )
    data = bytearray(b'%PDF-1.4\n')
    offsets = []
    for index, obj in enumerate(objects, 1):
        offsets.append(len(data))
        data.extend(b'%d 0 obj\n' % index + obj + b'\nendobj\n')
    xref_offset = len(data)
    data.extend(b'xref\n0 6\n0000000000 65535 f \n')
    for offset in offsets:
        data.extend(b'%010d 00000 n \n' % offset)
    data.extend(b'trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n' % xref_offset)
    return bytes(data)


@override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
class PortalRegressionTests(TestCase):
    password = 'Fictional-Portal-Password-72!'

    def test_registration_login_logout_and_role_dashboards(self):
        for role, template in (
            ('job_seeker', 'accounts/jobseeker_dashboard.html'),
            ('recruiter', 'accounts/recruiter_dashboard.html'),
        ):
            with self.subTest(role=role):
                email = f'{role}@example.test'
                response = self.client.post(reverse('register'), {
                    'username': role, 'email': email, 'role': role,
                    'password1': self.password, 'password2': self.password,
                })
                self.assertRedirects(response, reverse('dashboard'))
                user = get_user_model().objects.get(email=email)
                self.assertEqual(user.role, role)
                self.assertTrue(Profile.objects.filter(user=user).exists())
                self.assertTemplateUsed(self.client.get(reverse('dashboard')), template)
                self.assertRedirects(self.client.get(reverse('logout')), reverse('login'))
                self.assertNotIn('_auth_user_id', self.client.session)
                response = self.client.post(reverse('login'), {'username': email, 'password': self.password})
                self.assertRedirects(response, reverse('dashboard'))
                self.assertEqual(self.client.session['_auth_user_id'], str(user.pk))
                self.client.get(reverse('logout'))

    def test_recruiter_posts_active_job_and_public_can_browse_it(self):
        recruiter = get_user_model().objects.create_user(
            username='fictional_recruiter', email='recruiter@example.test', role='recruiter',
        )
        self.client.force_login(recruiter)
        self.assertEqual(self.client.get(reverse('post_job')).status_code, 200)
        response = self.client.post(reverse('post_job'), {
            'title': 'Junior Backend Developer', 'company': 'Fictional Library', 'location': 'Remote',
            'description': 'Build a Django catalog.', 'required_skills': 'Django, Docker',
            'employment_type': 'full_time', 'experience_level': 'entry', 'is_active': 'on',
        })
        job = Job.objects.get(recruiter=recruiter)
        self.assertTrue(job.is_active)
        self.assertRedirects(response, reverse('job_detail', args=[job.pk]))
        self.client.logout()
        self.assertContains(self.client.get(reverse('job_list')), job.title)
        self.assertContains(self.client.get(reverse('job_detail', args=[job.pk])), job.description)
        api_jobs = reverse('api_jobs')
        self.assertContains(self.client.get(api_jobs, HTTP_ACCEPT='application/json'), job.title)
        self.assertContains(self.client.get(api_jobs, HTTP_ACCEPT='text/html'), job.title)

    def test_login_only_follows_same_site_return_url(self):
        user = get_user_model().objects.create_user(
            username='fictional_return_user', email='return@example.test', password=self.password,
        )
        for destination, expected in (
            (reverse('job_list'), reverse('job_list')),
            ('https://outside.example.test/', reverse('dashboard')),
        ):
            with self.subTest(destination=destination):
                url = reverse('login', query={'next': destination})
                response = self.client.post(url, {'username': user.email, 'password': self.password})
                self.assertRedirects(response, expected, fetch_redirect_response=False)
                self.client.logout()

    def test_pdf_upload_analysis_and_application(self):
        users = get_user_model().objects
        seeker = users.create_user(username='fictional_candidate', email='candidate@example.test')
        recruiter = users.create_user(username='fictional_owner', email='owner@example.test', role='recruiter')
        Profile.objects.get_or_create(user=seeker)
        job = Job.objects.create(
            recruiter=recruiter, title='Django Developer', company='Fictional Library', location='Remote',
            description='Build Django applications.', required_skills='Django, Docker',
        )
        self.client.force_login(seeker)
        with TemporaryDirectory() as files_root, patch('resume_analyzer.ai_service.genai.Client') as gemini_client:
            media_root = Path(files_root) / 'media'
            self.enterContext(override_settings(MEDIA_ROOT=media_root, APPLICATION_RESUME_ROOT=Path(files_root) / 'private'))
            document = SimpleUploadedFile('fictional.pdf', fictional_pdf(), content_type='application/pdf')
            upload = self.client.post(reverse('edit_profile'), {
                'resume': document, 'skills': 'Python, Django', 'experience_years': '0',
            })
            self.assertRedirects(upload, reverse('profile'))
            profile = Profile.objects.get(user=seeker)
            self.assertTrue(Path(profile.resume.path).is_relative_to(media_root))
            self.assertIn('Python and Django library catalog', extract_text_from_pdf(profile.resume.path))

            page = self.client.get(reverse('analyze_resume_for_job', args=[job.pk]))
            self.assertContains(page, '50%')
            analysis = page.context['analysis']
            self.assertEqual(analysis['matched_skills'], ['django'])
            self.assertEqual(analysis['missing_skills'], ['docker'])
            self.assertEqual(analysis['skill_suggestions'][0]['skill'], 'docker')
            self.assertIn('docker', analysis['skill_suggestions'][0]['resource_url'])

            apply_url = reverse('apply_to_job', args=[job.pk])
            self.assertEqual(self.client.get(apply_url).status_code, 200)
            submitted = self.client.post(apply_url, {'resume_source': 'existing', 'cover_letter': 'Fictional application.'})
            application = Application.objects.get(applicant=seeker, job=job)
            detail_url = reverse('application_detail', args=[application.pk])
            self.assertRedirects(submitted, detail_url)
            self.assertContains(self.client.get(detail_url), 'Fictional application.')
            self.assertEqual(application.resume_score, 50.0)
            self.assertEqual(application.get_missing_skills_list(), ['docker'])
            self.assertEqual(len(mail.outbox), 1)
            self.assertContains(self.client.get(reverse('my_applications')), job.title)
            self.client.post(apply_url, {'cover_letter': 'Duplicate fictional application.'})
            self.assertEqual(Application.objects.filter(applicant=seeker, job=job).count(), 1)

            self.client.force_login(recruiter)
            self.assertContains(self.client.get(reverse('job_applicants', args=[job.pk])), seeker.username)
            self.assertContains(self.client.get(detail_url), 'Applied')
            updated = self.client.post(reverse('update_application_status', args=[application.pk]), {
                'status': 'shortlisted', 'recruiter_notes': 'Fictional shortlist note.',
            })
            self.assertRedirects(updated, reverse('job_applicants', args=[job.pk]))
            self.client.force_login(seeker)
            shortlist_page = self.client.get(detail_url)
            self.assertContains(shortlist_page, 'Shortlisted')
            self.assertContains(shortlist_page, 'Fictional shortlist note.')
            gemini_client.assert_not_called()

    def test_jwt_can_authenticate_the_profile_endpoint(self):
        user = get_user_model().objects.create_user(
            username='fictional_jwt_user', email='jwt@example.test', password=self.password,
        )
        Profile.objects.get_or_create(user=user)
        token = self.client.post(reverse('token_obtain_pair'), {
            'email': user.email, 'password': self.password,
        })
        self.assertEqual(token.status_code, 200)
        credentials = token.json()
        profile = self.client.get(reverse('api_me'), HTTP_AUTHORIZATION=f'Bearer {credentials["access"]}')
        self.assertEqual(profile.status_code, 200)
        self.assertEqual(self.client.post(reverse('token_refresh'), {'refresh': credentials['refresh']}).status_code, 200)
