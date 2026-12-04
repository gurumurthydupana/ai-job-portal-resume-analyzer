from io import BytesIO
import subprocess
from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase
from pdfminer.pdfdocument import PDFPasswordIncorrect
from PIL import Image

from accounts.forms import JobSeekerProfileForm

from .pdf import InvalidResume, MAX_RESUME_PAGES, _parse, read_resume, resume_filename
from .test_portal_regression import fictional_pdf


class ResumePDFSecurityTests(SimpleTestCase):
    def test_worker_returns_text_for_a_real_pdf_and_rejects_blank_or_malformed_pdfs(self):
        self.assertIn('Django', read_resume(BytesIO(fictional_pdf()))[1])
        with self.assertRaisesRegex(InvalidResume, 'selectable text'):
            read_resume(BytesIO(fictional_pdf('')))
        scanned = BytesIO()
        with Image.new('RGB', (32, 32), color='white') as image:
            image.save(scanned, format='PDF')
        scanned.seek(0)
        with self.assertRaisesRegex(InvalidResume, 'selectable text'):
            read_resume(scanned)
        with self.assertRaisesRegex(InvalidResume, 'readable'):
            read_resume(BytesIO(b'%PDF-1.4\n%%EOF'))

    def test_parser_refuses_password_protected_or_overlong_documents(self):
        with patch('pdfplumber.open', side_effect=PDFPasswordIncorrect):
            self.assertEqual(_parse_content(fictional_pdf()), {'error': 'encrypted'})
        with patch('pdfplumber.open') as open_pdf:
            document = open_pdf.return_value.__enter__.return_value
            document.doc.encryption = None
            document.pages = [None] * (MAX_RESUME_PAGES + 1)
            self.assertEqual(_parse_content(fictional_pdf()), {'error': 'pages'})

    def test_parser_timeout_becomes_a_safe_validation_error(self):
        with patch('resume_analyzer.pdf.subprocess.run', side_effect=subprocess.TimeoutExpired('parser', 6)):
            with self.assertRaisesRegex(InvalidResume, 'allowed limits'):
                read_resume(BytesIO(fictional_pdf()))

    def test_profile_rejects_invalid_upload_and_rewinds_valid_upload(self):
        for content, valid in ((b'Not a PDF', False), (fictional_pdf(), True)):
            with self.subTest(valid=valid):
                upload = SimpleUploadedFile('fictional.pdf', content)
                form = JobSeekerProfileForm({'experience_years': 0}, {'resume': upload})
                self.assertEqual(form.is_valid(), valid)
                if valid:
                    self.assertEqual(form.cleaned_data['resume'].read(), content)
                else:
                    self.assertIn('not a valid PDF', form.errors['resume'][0])

    def test_display_filename_removes_path_and_control_characters(self):
        self.assertEqual(resume_filename('../fictional\\candidate.pdf'), 'candidate.pdf')
        self.assertEqual(resume_filename('fictional\u202eresume.pdf'), 'fictionalresume.pdf')


def _parse_content(content):
    class ParserInput:
        buffer = BytesIO(content)

    with patch('resume_analyzer.pdf.sys.stdin', ParserInput()), patch('resume_analyzer.pdf.sys.platform', 'win32'):
        return _parse()
