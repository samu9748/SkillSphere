"""API exception handler: turn DB/model errors into clean JSON, never a 500 page."""
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError
from django.db.models import ProtectedError
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import exception_handler


def api_exception_handler(exc, context):
    response = exception_handler(exc, context)
    if response is not None:
        return response
    if isinstance(exc, DjangoValidationError):
        detail = exc.message_dict if hasattr(exc, "error_dict") else exc.messages
        return Response(detail, status=status.HTTP_400_BAD_REQUEST)
    if isinstance(exc, (IntegrityError, ProtectedError)):
        return Response({"detail": "This operation conflicts with existing data."},
                        status=status.HTTP_409_CONFLICT)
    return None
