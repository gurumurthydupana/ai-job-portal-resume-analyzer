from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone
from django.utils.formats import date_format

from accounts.models import Profile
from applications.models import Application
from jobs.models import Job


class RestoredPortalPageTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        users = get_user_model().objects
        cls.applicant = users.create_user(username='fictional_candidate', email='candidate@example.test')
        cls.other_applicant = users.create_user(username='another_candidate', email='other-candidate@example.test')
        cls.recruiter = users.create_user(username='fictional_recruiter', email='recruiter@example.test', role='recruiter')
        cls.other_recruiter = users.create_user(username='another_recruiter', email='other-owner@example.test', role='recruiter')
        Profile.objects.update_or_create(user=cls.applicant, defaults={
            'phone': '555-0100', 'full_name': 'Private Candidate Name', 'bio': 'Private profile draft',
            'resume': 'resumes/fictional-private.pdf',
        })
        cls.job = Job.objects.create(
            recruiter=cls.recruiter, title='Backend Developer', company='Fictional Library', location='Remote',
            description='Maintain a catalog.', required_skills='Django, Docker',
        )
        cls.other_job = Job.objects.create(
            recruiter=cls.other_recruiter, title='Unrelated Posting', company='Another Fictional Company',
            location='Remote', description='Other work.', required_skills='SQL',
        )
        cls.application = Application.objects.create(
            applicant=cls.applicant, job=cls.job, cover_letter='Private fictional letter <example>',
            resume_score=50.0, matched_skills='Django', missing_skills='Docker',
        )

    def test_application_detail_shows_details_only_to_applicant_and_posting_recruiter(self):
        url = reverse('application_detail', args=[self.application.pk])
        for user in (self.applicant, self.recruiter):
            with self.subTest(user=user.username):
                self.client.force_login(user)
                page = self.client.get(url)
                self.assertTemplateUsed(page, 'applications/application_detail.html')
                for text in (self.job.title, self.job.company, 'Applied', '50%', 'Docker'):
                    self.assertContains(page, text)
                applied_date = date_format(timezone.localtime(self.application.applied_at), 'M d, Y')
                self.assertContains(page, applied_date)
                self.assertContains(page, 'Private fictional letter &lt;example&gt;')
                self.assertNotContains(page, 'Private fictional letter <example>')
                self.assertIn('no-store', page.headers['Cache-Control'])

    def test_application_detail_blocks_anonymous_and_unrelated_users(self):
        url = reverse('application_detail', args=[self.application.pk])
        self.assertRedirects(self.client.get(url), f"{reverse('login')}?next={url}")
        for user in (self.other_applicant, self.other_recruiter):
            with self.subTest(user=user.username):
                self.client.force_login(user)
                page = self.client.get(url, follow=True)
                self.assertRedirects(page, reverse('dashboard'))
                self.assertNotContains(page, 'Private fictional letter')

    def test_public_profile_omits_private_fields(self):
        url = reverse('public_profile', args=[self.applicant.pk])
        page = self.client.get(url)
        self.assertTemplateUsed(page, 'accounts/public_profile.html')
        self.assertContains(page, self.applicant.username)
        self.assertContains(page, 'Job Seeker')
        for private in (self.applicant.email, '555-0100', 'Private profile draft', 'fictional-private.pdf', 'Private Candidate Name'):
            self.assertNotContains(page, private)
        self.assertEqual(self.client.get(reverse('public_profile', args=[self.applicant.pk + 1000])).status_code, 404)

    def test_owner_can_edit_and_close_a_job(self):
        self.client.force_login(self.recruiter)
        url = reverse('edit_job', args=[self.job.pk])
        page = self.client.get(url)
        self.assertTemplateUsed(page, 'jobs/edit_job.html')
        self.assertContains(page, 'Save Changes')
        self.assertContains(page, 'csrfmiddlewaretoken')
        form_data = {
            'title': 'Updated Backend Developer', 'company': self.job.company, 'location': self.job.location,
            'description': self.job.description, 'required_skills': self.job.required_skills,
            'employment_type': self.job.employment_type, 'experience_level': self.job.experience_level,
        }
        self.assertRedirects(self.client.post(url, {**form_data, 'is_active': 'on'}), reverse('job_detail', args=[self.job.pk]))
        self.assertRedirects(self.client.post(url, form_data), reverse('my_jobs'))
        self.job.refresh_from_db()
        self.assertEqual(self.job.title, form_data['title'])
        self.assertFalse(self.job.is_active)
        self.assertTrue(Application.objects.filter(pk=self.application.pk).exists())

    def test_delete_confirmation_is_read_only_and_post_requires_csrf(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.recruiter)
        url = reverse('delete_job', args=[self.job.pk])
        confirmation = client.get(url)
        self.assertTemplateUsed(confirmation, 'jobs/delete_job_confirm.html')
        self.assertContains(confirmation, 'also deletes its applications')
        self.assertTrue(Job.objects.filter(pk=self.job.pk).exists())
        self.assertEqual(client.post(url).status_code, 403)
        self.assertTrue(Application.objects.filter(pk=self.application.pk).exists())
        self.assertRedirects(client.post(url, HTTP_X_CSRFTOKEN=client.cookies['csrftoken'].value), reverse('dashboard'))
        self.assertFalse(Job.objects.filter(pk=self.job.pk).exists())
        self.assertFalse(Application.objects.filter(pk=self.application.pk).exists())

    def test_edit_and_delete_block_nonowners_for_get_and_post(self):
        for name in ('edit_job', 'delete_job'):
            url = reverse(name, args=[self.job.pk])
            self.client.logout()
            self.assertRedirects(self.client.get(url), f"{reverse('login')}?next={url}")
            for outsider in (self.other_recruiter, self.applicant):
                self.client.force_login(outsider)
                self.assertEqual(self.client.get(url).status_code, 404)
                self.assertEqual(self.client.post(url, {'title': 'Unauthorized edit'}).status_code, 404)
        self.job.refresh_from_db()
        self.assertEqual(self.job.title, 'Backend Developer')

    def test_posted_jobs_list_is_limited_to_own_jobs_and_recruiter_role(self):
        url = reverse('my_jobs')
        self.assertRedirects(self.client.get(url), f"{reverse('login')}?next={url}")
        self.client.force_login(self.applicant)
        self.assertRedirects(self.client.get(url), reverse('dashboard'))
        self.client.force_login(self.recruiter)
        page = self.client.get(url)
        self.assertTemplateUsed(page, 'jobs/my_jobs.html')
        self.assertContains(page, self.job.title)
        self.assertNotContains(page, self.other_job.title)
        self.client.force_login(self.other_recruiter)
        page = self.client.get(url)
        self.assertContains(page, self.other_job.title)
        self.assertNotContains(page, self.job.title)
