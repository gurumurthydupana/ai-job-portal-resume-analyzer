from rest_framework import serializers
from jobs.serializers import JobSerializer
from accounts.serializers import UserSerializer
from jobs.models import Job

from .forms import ApplicationForm
from .models import Application


class ApplicationSerializer(serializers.ModelSerializer):
    job = JobSerializer(read_only=True)
    applicant = UserSerializer(read_only=True)
    score_badge = serializers.SerializerMethodField()

    class Meta:
        model = Application
        fields = [
            'id', 'job', 'applicant', 'cover_letter',
            'resume_score', 'matched_skills', 'missing_skills',
            'status', 'applied_at', 'score_badge',
        ]
        read_only_fields = ['id', 'applicant', 'resume_score', 'matched_skills', 'missing_skills', 'applied_at']

    def get_score_badge(self, obj):
        return obj.get_score_badge_class()


class ApplicationSubmissionSerializer(serializers.Serializer):
    job_id = serializers.PrimaryKeyRelatedField(queryset=Job.objects.filter(is_active=True))
    resume_source = serializers.ChoiceField(choices=ApplicationForm.base_fields['resume_source'].choices)
    resume = serializers.FileField(required=False)
    update_profile_resume = serializers.BooleanField(required=False)
    cover_letter = serializers.CharField(required=False, allow_blank=True, style={'base_template': 'textarea.html'})


class ApplicationReviewSerializer(ApplicationSerializer):
    class Meta(ApplicationSerializer.Meta):
        read_only_fields = tuple(field for field in ApplicationSerializer.Meta.fields if field != 'status')
