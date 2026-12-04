import json
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from accounts.models import Profile
from jobs.models import Job

from . import ai_service, demo_insights
from .ai_schema import ResumeInsights
from .test_ai_service import example_response


@override_settings(
    CACHES={'default': {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache', 'LOCATION': 'resume-insights-tests'}},
    GEMINI_API_KEY='mock-test-key',
    GEMINI_MODEL='gemini-3.5-flash-lite',
)
class ResumeInsightsViewTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        users = get_user_model().objects
        cls.seeker = users.create_user(username='seeker', email='seeker@example.test')
        cls.other = users.create_user(username='other', email='other@example.test')
        cls.recruiter = users.create_user(username='recruiter', email='recruiter@example.test', role='recruiter')
        Profile.objects.update_or_create(user=cls.seeker, defaults={'resume': 'resumes/fictional-test-record.pdf'})
        cls.job = Job.objects.create(
            recruiter=cls.recruiter, title='Junior Developer', company='Fictional Hiring',
            location='Remote', description='Test posting text excluded from the AI request.',
            required_skills='Django, Docker',
        )
        cls.inactive_job = Job.objects.create(
            recruiter=cls.recruiter, title='Closed job', company='Fictional Hiring',
            location='Remote', description='Closed posting', required_skills='Django', is_active=False,
        )

    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.client.force_login(self.seeker)
        self.url = reverse('generate_resume_insights', args=[self.job.pk])
        self.data = {'mode': 'demo', 'consent': '1'}
        self.fake_response = example_response()
        self.fake_response['semantic_matching']['missing'].pop()  # The demo job has no Git requirement.
        self.insights = ResumeInsights.model_validate(self.fake_response)
        self.real_generate = ai_service.generate_resume_insights
        service_patch = patch.object(ai_service, 'generate_resume_insights', return_value=self.insights)
        self.generate = service_patch.start()
        self.addCleanup(service_patch.stop)

    def assert_error(self, response, status, code):
        self.assertEqual(response.status_code, status)
        self.assertEqual(response.json()['error']['code'], code)
        self.assertNotIn('mock-private-detail', response.content.decode())

    def use_cache_clock(self):
        clock = SimpleNamespace(now=1000)
        fake_time = SimpleNamespace(time=lambda: clock.now)
        # BaseCache calculates expiry and LocMemCache compares it.
        for backend in ('base', 'locmem'):
            self.enterContext(patch(f'django.core.cache.backends.{backend}.time', fake_time))
        return clock

    def test_authentication_is_required(self):
        self.client.logout()
        self.assert_error(self.client.post(self.url, self.data), 401, 'authentication_required')
        self.generate.assert_not_called()

    def test_role_must_be_job_seeker(self):
        self.client.force_login(self.recruiter)
        forged_role = {**self.data, 'role': 'job_seeker'}
        self.assert_error(self.client.post(self.url, forged_role), 403, 'job_seeker_required')
        self.generate.assert_not_called()

    def test_missing_and_inactive_jobs_have_the_same_error(self):
        for job_id in (self.inactive_job.pk, self.job.pk + 10_000):
            with self.subTest(job_id=job_id):
                response = self.client.post(reverse('generate_resume_insights', args=[job_id]), self.data)
                self.assert_error(response, 404, 'job_not_found')
        self.generate.assert_not_called()

    def test_get_is_rejected(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 405)
        self.assertEqual(response['Allow'], 'POST')
        self.generate.assert_not_called()

    def test_explicit_consent_is_required_even_with_cached_results(self):
        for data in ({'mode': 'demo'}, {**self.data, 'consent': '0'}, {**self.data, 'consent': ['0', '1']}):
            with self.subTest(data=data):
                self.assert_error(self.client.post(self.url, data), 400, 'consent_required')
        self.generate.assert_not_called()
        self.assertEqual(self.client.post(self.url, self.data).status_code, 200)
        self.assert_error(self.client.post(self.url, {'mode': 'demo'}), 400, 'consent_required')
        self.generate.assert_called_once()

    def test_missing_csrf_token_is_rejected_and_results_page_sets_cookie(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.seeker)
        self.assertEqual(client.post(self.url, self.data).status_code, 403)
        self.generate.assert_not_called()

        page = client.get(reverse('analyze_resume'))
        self.assertEqual(page.status_code, 200)
        token = client.cookies[settings.CSRF_COOKIE_NAME].value
        response = client.post(self.url, self.data, HTTP_X_CSRFTOKEN=token)
        self.assertEqual(response.status_code, 200)
        self.generate.assert_called_once()

    def test_success_sends_only_server_owned_demo_inputs(self):
        self.generate.side_effect = self.real_generate
        with patch.object(ai_service.genai, 'Client') as sdk:
            generate_content = sdk.return_value.__enter__.return_value.models.generate_content
            generate_content.return_value = SimpleNamespace(text=json.dumps(self.fake_response))
            response = self.client.post(self.url, self.data)
        generate_content.assert_called_once()
        self.assertEqual(json.loads(generate_content.call_args.kwargs['contents']), {
            'resume_text': demo_insights.DEMO_RESUME,
            'job_description': demo_insights.DEMO_JOB,
            'required_skills': list(demo_insights.DEMO_SKILLS),
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {'mode': 'demo', 'cached': False, 'insights': self.fake_response})
        self.assertIn('no-store', response['Cache-Control'])
        self.assertIn('private', response['Cache-Control'])
        self.generate.assert_called_once_with(
            demo_insights.DEMO_RESUME, demo_insights.DEMO_JOB, demo_insights.DEMO_SKILLS, synthetic_data=True,
        )

    def test_real_resume_mode_and_untrusted_fields_are_rejected(self):
        self.assert_error(self.client.post(self.url, {**self.data, 'mode': 'real'}), 400, 'demo_only')
        for field in ('resume_path', 'resume_text', 'job_description', 'user_id', 'profile_id', 'synthetic_data'):
            with self.subTest(field=field):
                response = self.client.post(self.url, {**self.data, field: 'mock-private-detail'})
                self.assert_error(response, 400, 'invalid_input')
        self.generate.assert_not_called()

    def test_other_user_cannot_retrieve_first_users_result(self):
        self.assertEqual(self.client.post(self.url, self.data).status_code, 200)
        self.client.force_login(self.other)  # The second user has no resume to read.
        self.assert_error(
            self.client.post(self.url, {**self.data, 'user_id': self.seeker.pk}), 400, 'invalid_input',
        )

        different = deepcopy(self.fake_response)
        different['resume_feedback']['keywords'] = []
        self.generate.return_value = ResumeInsights.model_validate(different)
        response = self.client.post(self.url, self.data)
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()['cached'])
        self.assertEqual(response.json()['insights'], different)

        self.client.force_login(self.seeker)
        response = self.client.post(self.url, self.data)
        self.assertTrue(response.json()['cached'])
        self.assertEqual(response.json()['insights'], self.fake_response)
        self.assertEqual(self.generate.call_count, 2)

    def test_matching_cached_post_reuses_result_and_inactive_job_blocks_cache(self):
        self.assertEqual(self.client.post(self.url, self.data).status_code, 200)
        cached = self.client.post(self.url, self.data)
        self.assertEqual(cached.status_code, 200)
        self.assertTrue(cached.json()['cached'])
        self.assertEqual(cached.json()['insights'], self.fake_response)
        Job.objects.filter(pk=self.job.pk).update(is_active=False)
        self.assert_error(self.client.post(self.url, self.data), 404, 'job_not_found')
        self.generate.assert_called_once()

    def test_cached_result_expires(self):
        clock = self.use_cache_clock()
        self.assertFalse(self.client.post(self.url, self.data).json()['cached'])
        clock.now += demo_insights.RESULT_TTL - 1
        self.assertTrue(self.client.post(self.url, self.data).json()['cached'])
        clock.now += 2
        self.assertFalse(self.client.post(self.url, self.data).json()['cached'])
        self.assertEqual(self.generate.call_count, 2)

    def test_cache_identity_includes_job_fixture_model_prompt_schema_and_version(self):
        clock = self.use_cache_clock()
        schema = {**ResumeInsights.model_json_schema(), 'title': 'Changed schema'}
        self.assertFalse(self.client.post(self.url, self.data).json()['cached'])
        for change in (
            patch.object(demo_insights, 'DEMO_RESUME', 'Changed fictional resume'),
            patch.object(ai_service, 'SYSTEM_INSTRUCTIONS', 'Changed prompt'),
            patch.object(ResumeInsights, 'model_json_schema', return_value=schema),
            patch.object(demo_insights, 'CACHE_VERSION', demo_insights.CACHE_VERSION + 1),
            override_settings(GEMINI_MODEL='changed-model'),
        ):
            clock.now += demo_insights.REQUEST_COOLDOWN + 1
            with change:
                self.assertFalse(self.client.post(self.url, self.data).json()['cached'])
                self.assertTrue(self.client.post(self.url, self.data).json()['cached'])
        clock.now += demo_insights.REQUEST_COOLDOWN + 1
        Job.objects.filter(pk=self.inactive_job.pk).update(is_active=True)
        another_url = reverse('generate_resume_insights', args=[self.inactive_job.pk])
        self.assertFalse(self.client.post(another_url, self.data).json()['cached'])
        self.assertTrue(self.client.post(self.url, self.data).json()['cached'])
        self.assertEqual(self.generate.call_count, 7)

    def test_duplicate_request_during_generation_hits_server_cooldown(self):
        Job.objects.filter(pk=self.inactive_job.pk).update(is_active=True)
        another_url = reverse('generate_resume_insights', args=[self.inactive_job.pk])

        def generate(*args, **kwargs):
            if self.generate.call_count == 1:
                duplicate = self.client.post(self.url, self.data)
                self.assert_error(duplicate, 429, 'demo_cooldown')
                self.assertEqual(duplicate['Retry-After'], str(demo_insights.REQUEST_COOLDOWN))
                self.assert_error(self.client.post(another_url, self.data), 429, 'demo_cooldown')
            return self.insights

        self.generate.side_effect = generate
        self.assertEqual(self.client.post(self.url, self.data).status_code, 200)
        self.generate.assert_called_once()

    def test_gemini_errors_return_safe_messages_without_caching_failures(self):
        clock = self.use_cache_clock()
        for code, status in (
            ('missing_api_key', 503), ('invalid_api_key', 503), ('network_error', 503),
            ('timeout', 504), ('rate_limit', 429), ('invalid_model', 503),
            ('empty_response', 502), ('invalid_response', 502), ('api_error', 502), ('unexpected_error', 503),
        ):
            with self.subTest(code=code):
                self.generate.side_effect = ai_service.ResumeAIError(code, 'mock-private-detail')
                self.assert_error(self.client.post(self.url, self.data), status, code)
                self.assert_error(self.client.post(self.url, self.data), 429, 'demo_cooldown')
            clock.now += demo_insights.REQUEST_COOLDOWN + 1

        self.generate.side_effect = RuntimeError('mock-private-detail')
        self.assert_error(self.client.post(self.url, self.data), 503, 'unexpected_error')
        clock.now += demo_insights.REQUEST_COOLDOWN + 1
        self.generate.side_effect = None
        response = self.client.post(self.url, self.data)
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()['cached'])

    def test_rule_based_analysis_works_after_gemini_failure_and_on_refresh(self):
        self.generate.side_effect = ai_service.ResumeAIError('timeout', 'mock-private-detail')
        self.assert_error(self.client.post(self.url, self.data), 504, 'timeout')
        with patch('resume_analyzer.utils.extract_text_from_pdf', return_value='Built a Django project.') as extract:
            for _ in range(2):
                page = self.client.get(reverse('analyze_resume_for_job', args=[self.job.pk]))
                self.assertEqual(page.status_code, 200)
                analysis = page.context['analysis']
                self.assertEqual(analysis['score'], 50.0)
                self.assertEqual(analysis['matched_skills'], ['django'])
                self.assertEqual(analysis['missing_skills'], ['docker'])
            self.assertEqual(extract.call_count, 2)
        self.generate.assert_called_once()

    def test_results_page_places_demo_after_rule_based_results(self):
        with patch('resume_analyzer.utils.extract_text_from_pdf', return_value='Built a Django project.'):
            page = self.client.get(reverse('analyze_resume_for_job', args=[self.job.pk]))
        self.assertContains(page, '50%')
        self.assertContains(page, 'AI-Powered Resume Insights')
        self.assertContains(page, 'Powered by Google Gemini')
        self.assertContains(page, 'Demo Mode')
        self.assertContains(page, 'fictional resume and a fictional job description')
        self.assertContains(page, f'action="{self.url}" method="post"')
        self.assertContains(page, 'name="consent" value="1"')
        self.assertContains(page, 'name="csrfmiddlewaretoken"')
        self.assertContains(page, 'js/resume_insights.js')
        self.assertNotContains(page, 'mock-test-key')
        markup = page.content.decode()
        self.assertLess(markup.index('Recommended Learning Resources'), markup.index('id="ai-insights-demo"'))
        self.generate.assert_not_called()

    def test_no_demo_form_or_script_without_selected_job_results(self):
        page = self.client.get(reverse('analyze_resume'))
        self.assertContains(page, 'Select a job from the list')
        self.assertNotContains(page, 'id="ai-insights-demo"')
        self.assertNotContains(page, 'js/resume_insights.js')
        self.generate.assert_not_called()
