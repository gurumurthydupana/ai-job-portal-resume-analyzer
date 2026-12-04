import applications.storage
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('applications', '0001_initial')]

    operations = [
        migrations.AddField(
            model_name='application',
            name='submitted_resume',
            field=models.FileField(blank=True, storage=applications.storage.ApplicationResumeStorage(), upload_to='applications/'),
        ),
        migrations.AddField(
            model_name='application',
            name='submitted_resume_name',
            field=models.CharField(blank=True, max_length=255),
        ),
    ]
