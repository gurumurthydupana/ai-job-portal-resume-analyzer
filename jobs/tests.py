from django.contrib.auth import get_user_model
from django.core.management import CommandError, call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from .models import Job


class JobAPIPrivacyTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        users = get_user_model().objects
        cls.owner = users.create_user(username='recruiter', email='owner@example.test', role='recruiter')
        cls.other = users.create_user(username='other', email='other@example.test', role='recruiter')
        cls.admin = users.create_superuser(username='admin', email='admin@example.test')
        cls.staff = users.create_user(username='staff', email='staff@example.test', is_staff=True)
        cls.active = Job.objects.create(recruiter=cls.owner, title='Public role', company='Fictional Library')
        cls.inactive = Job.objects.create(
            recruiter=cls.owner, title='Private draft', company='Fictional Library', is_active=False,
        )

    def detail(self, job):
        return reverse('api_job_detail', args=[job.pk])

    def test_public_list_and_detail_only_show_public_recruiter_fields(self):
        expected_recruiter = {'id': self.owner.pk, 'username': 'recruiter'}
        response = self.client.get(reverse('api_jobs'))
        self.assertEqual([job['id'] for job in response.json()['results']], [self.active.pk])
        self.assertEqual(response.json()['results'][0]['recruiter'], expected_recruiter)
        response = self.client.get(self.detail(self.active))
        self.assertEqual(response.json()['recruiter'], expected_recruiter)
        self.assertNotContains(self.client.get(self.detail(self.active), HTTP_ACCEPT='text/html'), self.owner.email)

    def test_inactive_detail_requires_ownership_or_admin_view_permission(self):
        url = self.detail(self.inactive)
        self.assertEqual(self.client.get(url).status_code, 404)
        for user in (self.other, self.staff):
            self.client.force_login(user)
            self.assertEqual(self.client.get(url).status_code, 404)
        for user in (self.owner, self.admin):
            self.client.force_login(user)
            response = self.client.get(url)
            self.assertEqual(response.status_code, 200)
            self.assertIn('no-store', response.headers['Cache-Control'])

    def test_other_recruiter_cannot_change_owner_posting(self):
        self.client.force_login(self.other)
        self.assertEqual(self.client.delete(self.detail(self.active)).status_code, 403)
        self.assertEqual(self.client.delete(self.detail(self.inactive)).status_code, 404)
        self.client.force_login(self.owner)
        my_jobs = self.client.get(reverse('api_my_jobs')).json()['results']
        self.assertEqual({job['id'] for job in my_jobs}, {self.active.pk, self.inactive.pk})
        response = self.client.patch(self.detail(self.inactive), {'is_active': True}, content_type='application/json')
        self.assertEqual(response.status_code, 200)
        self.client.logout()
        self.assertEqual(self.client.get(self.detail(self.inactive)).status_code, 200)

    @override_settings(DJANGO_PRODUCTION=True)
    def test_production_rejects_known_local_demo_credentials(self):
        with self.assertRaisesMessage(CommandError, 'disposable local databases'):
            call_command('seed_data')
