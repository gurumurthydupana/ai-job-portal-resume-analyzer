from pathlib import Path

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.core.files.storage import FileSystemStorage
from django.utils.deconstruct import deconstructible


@deconstructible
class ApplicationResumeStorage(FileSystemStorage):
    """Keep submitted documents outside the directory served as public media."""

    def __init__(self):
        super().__init__(file_permissions_mode=0o600, directory_permissions_mode=0o700)

    @property
    def base_location(self):
        return settings.APPLICATION_RESUME_ROOT

    @property
    def location(self):
        directory = Path(self.base_location).resolve()
        if directory.is_relative_to(Path(settings.MEDIA_ROOT).resolve()):
            raise ImproperlyConfigured('APPLICATION_RESUME_ROOT must be outside MEDIA_ROOT.')
        return str(directory)

    def url(self, name):
        raise ValueError('Application resumes have no public URL.')
