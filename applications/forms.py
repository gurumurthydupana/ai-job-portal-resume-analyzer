from django import forms

from .resumes import prepare_resume, resume_filename


class ResumeSelectionForm(forms.Form):
    resume_source = forms.ChoiceField(choices=[('existing', 'Use Existing Resume'), ('new', 'Upload New Resume')])
    resume = forms.FileField(
        required=False, allow_empty_file=True,
        widget=forms.FileInput(attrs={'class': 'form-control', 'accept': '.pdf,application/pdf', 'aria-describedby': 'resume-size-help'}),
    )
    def __init__(self, *args, profile=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.profile_resume = profile.resume if profile else None
        self.existing_resume_name = ''
        if self.profile_resume and self.profile_resume.storage.exists(self.profile_resume.name):
            self.existing_resume_name = resume_filename(self.profile_resume.name)

    def clean(self):
        cleaned = super().clean()
        source = cleaned.get('resume_source')
        upload = cleaned.get('resume')
        if source == 'existing':
            if not self.existing_resume_name:
                self.add_error('resume_source', 'No profile resume is available. Upload a new PDF.')
            if not self.errors:
                try:
                    with self.profile_resume.open('rb') as file:
                        cleaned['prepared_resume'] = prepare_resume(file)
                except OSError:
                    self.add_error('resume_source', 'The profile resume could not be opened. Upload a new PDF.')
                except forms.ValidationError as exc:
                    self.add_error('resume_source', exc)
        elif source == 'new' and 'resume' not in self.errors:
            if not upload:
                self.add_error('resume', 'Choose a PDF resume to upload.')
            else:
                try:
                    cleaned['prepared_resume'] = prepare_resume(upload)
                except forms.ValidationError as exc:
                    self.add_error('resume', exc)
        return cleaned


class ApplicationForm(ResumeSelectionForm):
    update_profile_resume = forms.BooleanField(required=False, widget=forms.CheckboxInput(attrs={'class': 'form-check-input'}))
    cover_letter = forms.CharField(required=False, widget=forms.Textarea(attrs={'class': 'form-control', 'rows': 5}))

    def clean(self):
        cleaned = super().clean()
        if cleaned.get('resume_source') == 'existing':
            cleaned['update_profile_resume'] = False
        return cleaned
