
from django.contrib import admin
from .models import Student


@admin.register(Student)
class StudentAdmin(admin.ModelAdmin):

    actions = None

    list_display = (
        'student_id',
        'full_name',
        'email',
        'phone',
        'gender',
        'enrollment_date',
        'is_active',
    )

    list_filter = (
        'gender',
        'is_active',
        'enrollment_date',
    )

    search_fields = (
        'student_id',
        'full_name',
        'email',
        'phone',
    )

    ordering = ('full_name',)
