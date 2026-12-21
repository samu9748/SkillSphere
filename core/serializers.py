from django.utils.html import strip_tags
from rest_framework import serializers


class SanitizedSerializerMixin:
    """Strip HTML tags from free-text input (XSS hardening, task 186)."""

    def to_internal_value(self, data):
        validated = super().to_internal_value(data)
        for name, value in list(validated.items()):
            field = self.fields.get(name)
            if (
                isinstance(value, str)
                and isinstance(field, serializers.CharField)
                and field.style.get("input_type") != "password"
            ):
                validated[name] = strip_tags(value).strip()
        return validated


class SanitizedModelSerializer(SanitizedSerializerMixin, serializers.ModelSerializer):
    pass
