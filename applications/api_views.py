from django.db import DatabaseError
from rest_framework import generics, permissions, status
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response

from .forms import ApplicationForm
from .models import Application
from .resumes import submit_application
from .serializers import ApplicationReviewSerializer, ApplicationSerializer, ApplicationSubmissionSerializer


class ApplicationListCreateAPIView(generics.ListCreateAPIView):
    """
    GET  /api/applications/  — List current user's applications
    POST /api/applications/  — Apply to a job
    """
    serializer_class = ApplicationSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_serializer_class(self):
        if self.request.method == 'POST':
            return ApplicationSubmissionSerializer
        return ApplicationSerializer

    def get_queryset(self):
        user = self.request.user
        if user.is_recruiter():
            return Application.objects.filter(job__recruiter=user)
        return Application.objects.filter(applicant=user)

    def create(self, request, *args, **kwargs):
        if not request.user.is_job_seeker():
            raise PermissionDenied('Only job seekers can apply.')
        target = self.get_serializer(data=request.data)
        target.is_valid(raise_exception=True)
        job = target.validated_data['job_id']
        form = ApplicationForm(request.data, request.FILES, profile=getattr(request.user, 'profile', None))
        if not form.is_valid():
            raise ValidationError({name: list(errors) for name, errors in form.errors.items()})
        try:
            application, created = submit_application(
                applicant=request.user, job=job, resume=form.cleaned_data['prepared_resume'],
                cover_letter=form.cleaned_data['cover_letter'], update_profile=form.cleaned_data['update_profile_resume'],
            )
        except (DatabaseError, OSError):
            return Response({'detail': 'The application could not be saved. Please try again.'}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
        if not created:
            return Response({'detail': 'You have already applied for this job.'}, status=status.HTTP_409_CONFLICT)
        return Response(ApplicationSerializer(application, context=self.get_serializer_context()).data, status=status.HTTP_201_CREATED)


class ApplicationRetrieveAPIView(generics.RetrieveUpdateAPIView):
    """
    GET   /api/applications/<id>/  — View application details
    PATCH /api/applications/<id>/  — Recruiter updates status
    """
    serializer_class = ApplicationSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_serializer_class(self):
        if self.request.method in ('PUT', 'PATCH'):
            return ApplicationReviewSerializer
        return ApplicationSerializer

    def update(self, request, *args, **kwargs):
        if not request.user.is_recruiter():
            raise PermissionDenied('Only the posting recruiter can update an application.')
        return super().update(request, *args, **kwargs)

    def get_queryset(self):
        user = self.request.user
        if user.is_recruiter():
            return Application.objects.filter(job__recruiter=user)
        return Application.objects.filter(applicant=user)
