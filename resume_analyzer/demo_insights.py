"""Run the server-owned AI demo and cache validated results privately."""

from hashlib import sha256
import json

from django.conf import settings
from django.core.cache import cache

from . import ai_service
from .ai_schema import ResumeInsights


DEMO_RESUME = (
    'Built a Django library catalog with SQLite. '
    'Wrote SQL SELECT queries to filter books. '
    'Added views and templates to search the catalog.'
)
DEMO_JOB = 'This fictional backend role requires Django, SQL query optimization, and Docker.'
DEMO_SKILLS = ('Django', 'SQL query optimization', 'Docker')

RESULT_TTL = 60 * 60
REQUEST_COOLDOWN = 60
CACHE_VERSION = 1  # Bump when changing validation or the cached result contract.


class DemoRequestLimited(Exception):
    """The user has recently started a demo request on this cache worker."""


def get_demo_insights(user_id: int, job_id: int) -> tuple[dict, bool]:
    """Return validated demo data and whether it came from the cache."""
    inputs = (
        DEMO_RESUME, DEMO_JOB, DEMO_SKILLS, settings.GEMINI_MODEL,
        ai_service.SYSTEM_INSTRUCTIONS, ResumeInsights.model_json_schema(),
    )
    digest = sha256(json.dumps(inputs, sort_keys=True).encode()).hexdigest()
    result_key = f'resume-insights:demo:v{CACHE_VERSION}:{user_id}:{job_id}:{digest}'
    result = cache.get(result_key)
    if result is not None:
        return result, True

    # add() is atomic within Django's local-memory cache. Keep the key until its
    # TTL expires so failed calls and different job IDs share the same cooldown.
    accepted = cache.add(f'resume-insights:demo:cooldown:{user_id}', True, REQUEST_COOLDOWN)
    result = cache.get(result_key)
    if result is not None:
        return result, True
    if not accepted:
        raise DemoRequestLimited

    insights = ai_service.generate_resume_insights(DEMO_RESUME, DEMO_JOB, DEMO_SKILLS, synthetic_data=True)
    result = insights.model_dump(mode='json')
    cache.set(result_key, result, RESULT_TTL)
    return result, False
