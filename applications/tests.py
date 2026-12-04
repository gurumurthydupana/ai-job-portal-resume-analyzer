from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from accounts.models import Profile
from jobs.models import Job
from resume_analyzer.test_portal_regression import fictional_pdf

from .models import Application
from resume_analyzer.pdf import MAX_RESUME_BYTES


@override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
class SubmittedResumeTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        users = get_user_model().objects
        cls.seeker = users.create_user(username='seeker', email='seeker@example.test')
        cls.other = users.create_user(username='other', email='other@example.test')
        cls.recruiter = users.create_user(username='recruiter', email='recruiter@example.test', role='recruiter')
        cls.outside_owner = users.create_user(username='outsider', email='outsider@example.test', role='recruiter')
        cls.job = Job.objects.create(recruiter=cls.recruiter, title='Backend Developer', company='Fictional Co',
                                     location='Remote', description='Build services.', required_skills='Django, Docker')
        cls.other_job = Job.objects.create(recruiter=cls.outside_owner, title='Frontend Developer', company='Another Fictional Co',
                                           location='Remote', description='Build web pages.', required_skills='React')

    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.public_root = self.root / 'media'
        self.private_root = self.root / 'private'
        self.enterContext(override_settings(MEDIA_ROOT=self.public_root, APPLICATION_RESUME_ROOT=self.private_root))
        self.client.force_login(self.seeker)
        self.apply_url = reverse('apply_to_job', args=[self.job.pk])

    def save_profile_pdf(self, name='profile.pdf', data=None):
        profile, _ = Profile.objects.get_or_create(user=self.seeker)
        profile.resume.save(name, ContentFile(data if data is not None else fictional_pdf()))
        return profile

    def upload(self, name='job.pdf', data=None):
        return SimpleUploadedFile(name, data if data is not None else fictional_pdf(), content_type='application/pdf')

    def download(self, response):
        self.assertEqual(response.status_code, 200)
        try:
            return b''.join(response.streaming_content)
        finally:
            response.close()

    def test_existing_pdf_can_be_previewed_and_is_saved_as_a_private_snapshot(self):
        self.save_profile_pdf()
        for _ in range(2):
            page = self.client.get(self.apply_url)
            self.assertContains(page, 'profile.pdf')
            self.assertContains(page, reverse('profile_resume'))
        self.assertFalse(Application.objects.exists())
        preview = self.client.get(reverse('profile_resume'))
        self.assertIn('inline', preview.headers['Content-Disposition'])
        self.assertEqual(self.download(preview), fictional_pdf())

        response = self.client.post(self.apply_url, {'resume_source': 'existing'})
        application = Application.objects.get()
        detail = reverse('application_detail', args=[application.pk])
        self.assertRedirects(response, detail)
        self.assertContains(self.client.get(detail), 'profile.pdf')
        self.assertEqual(application.resume_score, 50.0)
        self.assertTrue(Path(application.submitted_resume.path).is_relative_to(self.private_root))
        with self.assertRaises(ValueError):
            _ = application.submitted_resume.url

        download_url = reverse('submitted_resume', args=[application.pk])
        for user in (self.seeker, self.recruiter):
            self.client.force_login(user)
            result = self.client.get(download_url)
            self.assertIn('attachment; filename="profile.pdf"', result.headers['Content-Disposition'])
            self.assertIn('no-store', result.headers['Cache-Control'])
            self.assertEqual(self.download(result), fictional_pdf())
        applicants = self.client.get(reverse('job_applicants', args=[self.job.pk]))
        self.assertContains(applicants, download_url)
        self.assertNotContains(applicants, reverse('profile_resume'))

    def test_new_pdf_does_not_replace_existing_profile_by_default(self):
        profile = self.save_profile_pdf()
        old_name = profile.resume.name
        new_data = fictional_pdf('Used Docker and Django.')
        response = self.client.post(self.apply_url, {'resume_source': 'new', 'resume': self.upload(data=new_data)})
        self.assertEqual(response.status_code, 302)
        application = Application.objects.get()
        self.assertEqual(application.resume_score, 100.0)
        profile.refresh_from_db()
        self.assertEqual(profile.resume.name, old_name)
        self.assertEqual(self.download(self.client.get(reverse('submitted_resume', args=[application.pk]))), new_data)

    def test_no_profile_resume_disables_existing_option_but_accepts_new_pdf(self):
        page = self.client.get(self.apply_url)
        self.assertContains(page, 'value="existing" disabled')
        self.assertContains(page, 'No profile resume is available.')
        self.assertContains(self.client.post(self.apply_url, {'resume_source': 'existing'}), 'Upload a new PDF')
        result = self.client.post(self.apply_url, {'resume_source': 'new', 'resume': self.upload()})
        self.assertEqual(result.status_code, 302)
        self.assertTrue(Application.objects.get().submitted_resume)
        self.assertFalse(Profile.objects.filter(user=self.seeker).exclude(resume__in=['', None]).exists())

    def test_invalid_or_missing_pdfs_cannot_create_applications(self):
        cases = [
            ({}, 'Choose a PDF resume to upload.'),
            ({'resume': self.upload('resume.txt')}, 'Select a PDF resume.'),
            ({'resume': self.upload(data=b'Not a PDF')}, 'This file is not a valid PDF.'),
            ({'resume': self.upload(data=b'%PDF-1.4\n%%EOF')}, 'Use a readable, unencrypted PDF resume.'),
            ({'resume': self.upload(data=b'x' * (MAX_RESUME_BYTES + 1))}, 'The resume must be 5 MB or smaller.'),
        ]
        for data, message in cases:
            with self.subTest(message=message):
                response = self.client.post(self.apply_url, {'resume_source': 'new', **data})
                self.assertContains(response, message)
        self.assertContains(self.client.post(self.apply_url, {'cover_letter': 'No selected resume'}), 'This field is required.')
        self.assertFalse(Application.objects.exists())
        self.assertFalse(self.private_root.exists())

    def test_opted_in_profile_update_leaves_earlier_submission_unchanged(self):
        profile = self.save_profile_pdf(data=fictional_pdf('Built a Django catalog.'))
        self.client.post(self.apply_url, {'resume_source': 'existing'})
        original = Application.objects.get(job=self.job)
        new_data = fictional_pdf('Developed a React client.')
        second_url = reverse('apply_to_job', args=[self.other_job.pk])
        result = self.client.post(second_url, {
            'resume_source': 'new', 'resume': self.upload('react.pdf', new_data), 'update_profile_resume': 'on',
        })
        self.assertEqual(result.status_code, 302)
        profile.refresh_from_db()
        self.assertTrue(profile.resume.name.endswith('react.pdf'))
        self.assertEqual(self.download(self.client.get(reverse('profile_resume'))), new_data)
        self.assertEqual(self.download(self.client.get(reverse('submitted_resume', args=[original.pk]))), fictional_pdf('Built a Django catalog.'))
        current = Application.objects.get(job=self.other_job)
        self.assertEqual(self.download(self.client.get(reverse('submitted_resume', args=[current.pk]))), new_data)

    def test_profile_can_be_updated_on_first_upload_and_a_later_edit_keeps_snapshot(self):
        self.assertEqual(self.client.post(self.apply_url, {
            'resume_source': 'new', 'resume': self.upload('first.pdf'), 'update_profile_resume': 'on',
        }).status_code, 302)
        application = Application.objects.get()
        edit_page = self.client.get(reverse('edit_profile'))
        self.assertContains(edit_page, reverse('profile_resume'))
        self.assertContains(edit_page, 'name="resume-clear"')
        self.assertNotContains(edit_page, '/media/resumes/')
        self.assertEqual(self.client.post(reverse('edit_profile'), {
            'resume': self.upload('later.pdf', fictional_pdf('Used React.')), 'experience_years': '0',
        }).status_code, 302)
        self.assertEqual(self.download(self.client.get(reverse('submitted_resume', args=[application.pk]))), fictional_pdf())

    def test_duplicate_submission_reuses_application_without_replacing_snapshot(self):
        self.client.post(self.apply_url, {'resume_source': 'new', 'resume': self.upload('first.pdf')})
        application = Application.objects.get()
        response = self.client.post(self.apply_url, {
            'resume_source': 'new', 'resume': self.upload('second.pdf', fictional_pdf('Used React.')),
            'update_profile_resume': 'on',
        })
        self.assertRedirects(response, reverse('application_detail', args=[application.pk]))
        self.assertEqual(Application.objects.count(), 1)
        application.refresh_from_db()
        self.assertEqual(application.submitted_resume_name, 'first.pdf')
        self.assertEqual(len(list(self.private_root.rglob('*.pdf'))), 1)

    def test_resume_access_requires_applicant_or_posting_recruiter(self):
        profile = self.save_profile_pdf()
        self.client.post(self.apply_url, {'resume_source': 'existing'})
        application = Application.objects.get()
        resume_url = reverse('submitted_resume', args=[application.pk])
        self.assertEqual(Client().get(resume_url).status_code, 302)
        for user in (self.other, self.outside_owner):
            self.client.force_login(user)
            self.assertEqual(self.client.get(resume_url).status_code, 404)
            self.assertEqual(self.client.get(reverse('profile_resume')).status_code, 404)
            self.assertEqual(self.client.get(profile.resume.url).status_code, 404)

    def test_legacy_application_is_accessible_without_substituting_profile_resume(self):
        self.save_profile_pdf()
        application = Application.objects.create(applicant=self.seeker, job=self.job)
        detail = self.client.get(reverse('application_detail', args=[application.pk]))
        self.assertContains(detail, 'No resume copy was saved for this application.')
        self.assertNotContains(detail, 'profile.pdf')
        self.assertEqual(self.client.get(reverse('submitted_resume', args=[application.pk])).status_code, 404)

    def test_post_requires_csrf_and_recruiters_cannot_apply(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.seeker)
        self.assertEqual(client.post(self.apply_url, {'resume_source': 'new', 'resume': self.upload()}).status_code, 403)
        self.client.force_login(self.recruiter)
        self.assertRedirects(self.client.post(self.apply_url, {'resume_source': 'new', 'resume': self.upload()}),
                             reverse('job_detail', args=[self.job.pk]))
        self.assertFalse(Application.objects.exists())

    def test_database_failure_rolls_back_application_and_new_files(self):
        profile = self.save_profile_pdf()
        original_name = profile.resume.name
        with patch.object(Profile, 'save', side_effect=OSError('Fictional storage failure')):
            response = self.client.post(self.apply_url, {
                'resume_source': 'new', 'resume': self.upload(), 'update_profile_resume': 'on',
            })
        self.assertContains(response, 'The application could not be saved.')
        self.assertFalse(Application.objects.exists())
        profile.refresh_from_db()
        self.assertEqual(profile.resume.name, original_name)
        self.assertEqual(list(self.private_root.rglob('*.pdf')), [])
        self.assertEqual(len(list(self.public_root.rglob('*.pdf'))), 1)

    def test_api_requires_resume_and_cannot_reassign_access_to_a_snapshot(self):
        api = reverse('api_applications')
        self.assertEqual(self.client.post(api, {'job_id': self.job.pk}).status_code, 400)
        result = self.client.post(api, {'job_id': self.job.pk, 'resume_source': 'new', 'resume': self.upload()})
        self.assertEqual(result.status_code, 201)
        application = Application.objects.get()
        self.assertTrue(application.submitted_resume)
        self.assertNotIn('submitted_resume', result.json())
        self.assertEqual(self.client.post(api, {'job_id': self.job.pk, 'resume_source': 'new', 'resume': self.upload()}).status_code, 409)
        detail = reverse('api_application_detail', args=[application.pk])
        review = {'job_id': self.other_job.pk, 'status': 'reviewed'}
        self.assertEqual(self.client.patch(detail, review, content_type='application/json').status_code, 403)
        self.client.force_login(self.outside_owner)
        self.assertEqual(self.client.patch(detail, review, content_type='application/json').status_code, 404)
        self.client.force_login(self.recruiter)
        self.assertEqual(self.client.patch(detail, review, content_type='application/json').status_code, 200)
        application.refresh_from_db()
        self.assertEqual(application.job, self.job)
        self.assertEqual(application.status, 'reviewed')

    def test_preview_uses_own_profile_resume_and_real_job_requirements(self):
        self.save_profile_pdf(data=fictional_pdf('Built a Django app.'))
        other_profile, _ = Profile.objects.get_or_create(user=self.other)
        other_profile.resume.save('someone-else.pdf', ContentFile(fictional_pdf('Used Docker.')))
        preview_url = reverse('preview_resume_match', args=[self.job.pk])
        confirmation = self.client.get(self.apply_url)
        self.assertContains(confirmation, f'data-preview-url="{preview_url}"')
        self.assertContains(confirmation, 'Analyze Resume Against Job Description')
        with patch('resume_analyzer.ai_service.genai.Client') as gemini:
            response = self.client.post(preview_url, {'resume_source': 'existing', 'profile_id': other_profile.pk})
        gemini.assert_not_called()
        self.assertEqual(response.status_code, 200)
        self.assertIn('no-store', response.headers['Cache-Control'])
        result = response.json()
        self.assertEqual((result['score'], result['total_required'], result['total_matched']), (50.0, 2, 1))
        self.assertEqual(result['matched_skills'], ['django'])
        self.assertEqual(result['missing_skills'], ['docker'])
        self.assertEqual(result['skill_suggestions'][0]['skill'], 'docker')
        self.assertIn('docker', result['improvement_suggestions'][0])
        self.assertFalse(Application.objects.exists())
        self.assertFalse(self.private_root.exists())

    def test_preview_of_new_pdf_leaves_database_and_files_unchanged_and_matches_submission(self):
        profile = self.save_profile_pdf(data=fictional_pdf('Built a Django app.'))
        original_name = profile.resume.name
        data = fictional_pdf('Used Docker.')
        preview_url = reverse('preview_resume_match', args=[self.job.pk])
        upload_temp = self.root / 'upload-temp'
        upload_temp.mkdir()
        with self.settings(FILE_UPLOAD_TEMP_DIR=upload_temp, FILE_UPLOAD_MAX_MEMORY_SIZE=0):
            preview = self.client.post(preview_url, {
                'resume_source': 'new', 'resume': self.upload(data=data),
                'update_profile_resume': 'on', 'cover_letter': 'Unsaved draft',
            })
        self.assertEqual(preview.status_code, 200)
        payload = preview.json()
        self.assertEqual(payload['matched_skills'], ['docker'])
        self.assertEqual(payload['missing_skills'], ['django'])
        self.assertFalse(Application.objects.exists())
        self.assertFalse(self.private_root.exists())
        self.assertEqual(list(upload_temp.iterdir()), [])
        profile.refresh_from_db()
        self.assertEqual(profile.resume.name, original_name)
        self.assertEqual(len(list(self.public_root.rglob('*.pdf'))), 1)

        submitted = self.client.post(self.apply_url, {
            'resume_source': 'new', 'resume': self.upload(data=data), 'resume_score': 100,
        })
        self.assertEqual(submitted.status_code, 302)
        saved = Application.objects.get()
        self.assertEqual(saved.resume_score, payload['score'])
        self.assertEqual(saved.get_matched_skills_list(), payload['matched_skills'])
        self.assertEqual(saved.get_missing_skills_list(), payload['missing_skills'])

    def test_choice_is_authoritative_and_submission_uses_current_requirements(self):
        profile = self.save_profile_pdf(data=fictional_pdf('Built a Django app.'))
        original_name = profile.resume.name
        preview_url = reverse('preview_resume_match', args=[self.job.pk])
        preview = self.client.post(preview_url, {'resume_source': 'existing', 'resume': self.upload(data=fictional_pdf('Used Docker.'))})
        self.assertEqual(preview.json()['matched_skills'], ['django'])
        Job.objects.filter(pk=self.job.pk).update(required_skills='Docker')
        submitted = self.client.post(self.apply_url, {
            'resume_source': 'existing', 'resume': self.upload(data=fictional_pdf('Used Docker.')),
            'update_profile_resume': 'on', 'resume_score': 100,
        })
        self.assertEqual(submitted.status_code, 302)
        self.assertEqual(Application.objects.get().resume_score, 0.0)
        profile.refresh_from_db()
        self.assertEqual(profile.resume.name, original_name)

    def test_preview_rejects_disallowed_requests_and_invalid_files(self):
        url = reverse('preview_resume_match', args=[self.job.pk])
        valid_source = {'resume_source': 'existing'}
        self.assertEqual(self.client.get(url).status_code, 405)
        self.assertEqual(Client().post(url, valid_source).status_code, 401)
        csrf_client = Client(enforce_csrf_checks=True)
        csrf_client.force_login(self.seeker)
        self.assertEqual(csrf_client.post(url, valid_source).status_code, 403)
        page = csrf_client.get(self.apply_url)
        self.assertContains(page, 'csrfmiddlewaretoken')
        token = csrf_client.cookies['csrftoken'].value
        response = csrf_client.post(url, valid_source, HTTP_X_CSRFTOKEN=token)
        self.assertEqual(response.status_code, 400)
        self.assertIn('resume_source', response.json()['errors'])

        for extra in ({}, {'resume': self.upload(data=b'text')}, {'resume': self.upload(data=b'x' * (MAX_RESUME_BYTES + 1))}):
            response = self.client.post(url, {'resume_source': 'new', **extra})
            self.assertEqual(response.status_code, 400)
            self.assertIn('resume', response.json()['errors'])
        Job.objects.filter(pk=self.job.pk).update(is_active=False)
        self.assertEqual(self.client.post(url, valid_source).status_code, 404)
        self.client.force_login(self.recruiter)
        self.assertEqual(self.client.post(url, valid_source).status_code, 403)
        self.assertFalse(Application.objects.exists())
