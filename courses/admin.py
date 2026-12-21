
from django.contrib import admin
from .models import Course, Enrollment


@admin.register(Course)
class CourseAdmin(admin.ModelAdmin):

    list_display = (
        'course_id',
        'course_name',
        'trainer',
        'duration',
        'fees',
        'start_date',
        'status',
    )

    list_filter = ('status', 'start_date')
    search_fields = ('course_id', 'course_name')
    ordering = ('course_name',)


@admin.register(Enrollment)
class EnrollmentAdmin(admin.ModelAdmin):

    list_display = (
        'student',
        'course',
        'enrollment_date',
        'status',
        'progress',
    )

    list_filter = ('status', 'enrollment_date')
    search_fields = (
        'student__student_id',
        'student__full_name',
        'course__course_id',
        'course__course_name',
    )

    ordering = ('-enrollment_date',)
