from django.core.exceptions import ValidationError
from django.core.validators import FileExtensionValidator

MAX_UPLOAD_MB = 5


def validate_file_size(file):
    if file.size > MAX_UPLOAD_MB * 1024 * 1024:
        raise ValidationError(f"File too large. Maximum size is {MAX_UPLOAD_MB} MB.")


document_extensions = FileExtensionValidator(["pdf", "doc", "docx"])
submission_extensions = FileExtensionValidator(["pdf", "doc", "docx", "zip", "txt", "py", "ipynb", "png", "jpg", "jpeg"])
