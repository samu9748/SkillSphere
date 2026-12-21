
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.contrib.auth.decorators import login_required

from .models import Course, Enrollment
from students.models import Student


@login_required
def available_courses(request):

    if request.user.role != 'student':
        messages.error(request, "Only students can access available courses.")
        return redirect('dashboard')

    try:
        student = request.user.student_profile
    except Student.DoesNotExist:
        messages.error(request, "Student profile not found.")
        return redirect('dashboard')

    courses = Course.objects.filter(
        status='active'
    ).select_related('trainer')

    enrolled_course_ids = Enrollment.objects.filter(
        student=student
    ).exclude(
        status='cancelled'
    ).values_list('course_id', flat=True)

    context = {
        'courses': courses,
        'enrolled_course_ids': enrolled_course_ids,
    }

    return render(request, 'courses/available_courses.html', context)


@login_required
def enroll_course(request, course_id):

    if request.user.role != 'student':
        messages.error(request, "Only students can enroll in courses.")
        return redirect('dashboard')

    if request.method != 'POST':
        return redirect('available_courses')

    try:
        student = request.user.student_profile
    except Student.DoesNotExist:
        messages.error(request, "Student profile not found.")
        return redirect('dashboard')

    course = get_object_or_404(
        Course,
        id=course_id,
        status='active'
    )

    enrollment, created = Enrollment.objects.get_or_create(
        student=student,
        course=course,
        defaults={
            'status': 'enrolled',
            'progress': 0,
        }
    )

    if created:
        messages.success(
            request,
            f"You have successfully enrolled in {course.course_name}!"
        )
    elif enrollment.status == 'cancelled':
        enrollment.status = 'enrolled'
        enrollment.save(update_fields=['status'])
        messages.success(
            request,
            f"You have successfully enrolled again in {course.course_name}!"
        )
    else:
        messages.info(
            request,
            "You are already enrolled in this course."
        )

    return redirect('available_courses')
