"""Validate and read a resume in a bounded, short-lived parser process."""

import json
import os
from pathlib import Path, PurePosixPath
import subprocess
import sys
from unicodedata import category


MAX_RESUME_BYTES = 5 * 1024 * 1024
MAX_RESUME_PAGES = 10
MAX_RESUME_TEXT = 100_000
PARSE_TIMEOUT_SECONDS = 6

PARSE_ERRORS = {
    'unreadable': 'Use a readable, unencrypted PDF resume.',
    'encrypted': 'Remove the password protection from your PDF and try again.',
    'pages': f'The resume must have {MAX_RESUME_PAGES} pages or fewer.',
    'text': 'The PDF contains too much text to analyze.',
    'empty': 'Use a PDF with selectable text. Blank or scanned resumes need a text layer.',
}


class InvalidResume(ValueError):
    """A safe validation error that can be displayed to an applicant."""


def resume_filename(name):
    basename = PurePosixPath(name.replace('\\', '/')).name
    return ''.join(character for character in basename if category(character) not in {'Cc', 'Cf'}).strip()


def read_resume(stream):
    try:
        content = stream.read(MAX_RESUME_BYTES + 1)
    except OSError as exc:
        raise InvalidResume(PARSE_ERRORS['unreadable']) from exc
    if len(content) > MAX_RESUME_BYTES:
        raise InvalidResume('The resume must be 5 MB or smaller.')
    if not content.startswith(b'%PDF-'):
        raise InvalidResume('This file is not a valid PDF.')
    if b'startxref' not in content or b'%%EOF' not in content:
        raise InvalidResume(PARSE_ERRORS['unreadable'])

    worker_environment = {'SystemRoot': os.environ['SystemRoot']} if os.name == 'nt' else {}
    try:
        result = subprocess.run(
            [sys.executable, '-I', str(Path(__file__).resolve())],
            input=content, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            timeout=PARSE_TIMEOUT_SECONDS, env=worker_environment, check=True,
        )
        response = json.loads(result.stdout)
    except (subprocess.TimeoutExpired, subprocess.CalledProcessError) as exc:
        raise InvalidResume('The PDF could not be processed within the allowed limits.') from exc
    except (OSError, ValueError) as exc:
        raise InvalidResume(PARSE_ERRORS['unreadable']) from exc

    if 'error' in response:
        raise InvalidResume(PARSE_ERRORS[response['error']])
    return content, response['text']


def _parse():
    if sys.platform == 'linux':
        import resource

        limit = 256 * 1024 * 1024
        resource.setrlimit(resource.RLIMIT_AS, (limit, limit))
        resource.setrlimit(resource.RLIMIT_CPU, (4, 5))

    from io import BytesIO

    import pdfplumber
    from pdfminer.pdfdocument import PDFPasswordIncorrect

    try:
        content = sys.stdin.buffer.read(MAX_RESUME_BYTES + 1)
        with pdfplumber.open(BytesIO(content)) as pdf:
            if pdf.doc.encryption:
                return {'error': 'encrypted'}
            pages = pdf.pages
            if len(pages) > MAX_RESUME_PAGES:
                return {'error': 'pages'}
            parts = []
            remaining = MAX_RESUME_TEXT
            for page in pages:
                text = page.extract_text() or ''
                remaining -= len(text) + 1
                if remaining < 0:
                    return {'error': 'text'}
                parts.append(text)
                page.close()
    except PDFPasswordIncorrect:
        return {'error': 'encrypted'}
    except Exception:
        return {'error': 'unreadable'}

    text = '\n'.join(parts)
    return {'text': text} if text.strip() else {'error': 'empty'}


if __name__ == '__main__':
    sys.stdout.buffer.write(json.dumps(_parse()).encode('utf-8'))
