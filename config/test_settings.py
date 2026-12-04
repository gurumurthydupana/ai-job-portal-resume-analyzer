from os import environ
from pathlib import Path
from runpy import run_path
from unittest.mock import patch

from django.core.exceptions import ImproperlyConfigured
from django.test import SimpleTestCase


class ProductionSettingsTests(SimpleTestCase):
    def load_production_settings(self, **overrides):
        production_environment = {
            'DEBUG': 'False',
            'DJANGO_PRODUCTION': 'True',
            'SECRET_KEY': 'synthetic-test-secret-only-19203-PwC-G7-41sbG!kGaY-xRp',
            'RENDER_EXTERNAL_HOSTNAME': 'example.onrender.com',
            'RENDER_EXTERNAL_URL': 'https://example.onrender.com',
            'ALLOWED_HOSTS': overrides.get('RENDER_EXTERNAL_HOSTNAME', 'example.onrender.com'),
            'MEDIA_ROOT': 'synthetic-media',
            'APPLICATION_RESUME_ROOT': 'synthetic-private',
            'SECURE_SSL_REDIRECT': 'True',
            'SECURE_HSTS_SECONDS': '0',
            'TRUST_PROXY_HTTPS_HEADER': 'False',
            'CSRF_TRUSTED_ORIGINS': 'https://example.onrender.com',
            **overrides,
        }
        with patch.dict(environ, production_environment, clear=True):
            return run_path(str(Path(__file__).with_name('settings.py')))

    def test_production_security_defaults_and_key_source(self):
        settings = self.load_production_settings(
            GEMINI_CONFIG_SOURCE='dotenv', GEMINI_MODEL='synthetic-environment-model',
        )
        self.assertEqual(settings['ALLOWED_HOSTS'], ['example.onrender.com'])
        self.assertEqual(settings['CSRF_TRUSTED_ORIGINS'], ['https://example.onrender.com'])
        self.assertTrue(settings['SESSION_COOKIE_SECURE'])
        self.assertTrue(settings['SESSION_COOKIE_HTTPONLY'])
        self.assertTrue(settings['CSRF_COOKIE_SECURE'])
        self.assertTrue(settings['SECURE_CONTENT_TYPE_NOSNIFF'])
        self.assertEqual(settings['X_FRAME_OPTIONS'], 'DENY')
        self.assertTrue(settings['SECURE_SSL_REDIRECT'])
        self.assertNotIn('SECURE_PROXY_SSL_HEADER', settings)
        self.assertEqual(settings['GEMINI_MODEL'], 'synthetic-environment-model')
        self.assertEqual(settings['GEMINI_API_KEY'], '')

    def test_production_rejects_unsafe_configuration(self):
        for environment in (
            {'DEBUG': 'True'},
            {'SECRET_KEY': ''},
            {'ALLOWED_HOSTS': '*'},
            {'ALLOWED_HOSTS': 'https://example.onrender.com'},
            {'CSRF_TRUSTED_ORIGINS': 'https://*.example.test'},
            {'CSRF_TRUSTED_ORIGINS': 'http://example.test'},
            {'APPLICATION_RESUME_ROOT': 'synthetic-media/private'},
        ):
            with self.subTest(environment=environment), self.assertRaises(ImproperlyConfigured):
                self.load_production_settings(**environment)

    def test_proxy_trust_requires_explicit_opt_in(self):
        settings = self.load_production_settings(TRUST_PROXY_HTTPS_HEADER='True')
        self.assertEqual(settings['SECURE_PROXY_SSL_HEADER'], ('HTTP_X_FORWARDED_PROTO', 'https'))
