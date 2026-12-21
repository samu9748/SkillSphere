from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST
from courses.models import Enrollment
from trainers.forms import TrainerCourseForm
from trainers.models import Trainer

@login_required
def trainer_dashboard(request):
    if request.user.role != 'trainer':
        messages.error(request, 'Only trainers can access the trainer dashboard.')
        return redirect('dashboard')
    try:
        trainer = request.user.trainer_profile
    except Trainer.DoesNotExist:
        messages.error(request, 'Trainer profile not found. Please contact the administrator.')
        return redirect('login')
    courses = trainer.courses.prefetch_related('enrollments__student').annotate(active_enrollment_count=Count('enrollments', filter=~Q(enrollments__status='cancelled'), distinct=True))
    context = {
        'trainer': trainer, 'courses': courses, 'total_courses': courses.count(),
        'total_students': Enrollment.objects.filter(course__trainer=trainer).exclude(status='cancelled').values('student_id').distinct().count(),
    }
    return render(request, 'trainers/dashboard.html', context)

@login_required
def trainer_course_create(request):
    trainer = _get_trainer_or_redirect(request)
    if not isinstance(trainer, Trainer):
        return trainer
    form = TrainerCourseForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        course = form.save(commit=False)
        course.trainer = trainer
        course.save()
        messages.success(request, 'Course created successfully.')
        return redirect('trainer_dashboard')
    return render(request, 'trainers/course_form.html', {'form': form, 'heading': 'Create Course'})

@login_required
def trainer_course_edit(request, course_id):
    trainer = _get_trainer_or_redirect(request)
    if not isinstance(trainer, Trainer):
        return trainer
    from courses.models import Course
    course = get_object_or_404(Course, pk=course_id, trainer=trainer)
    form = TrainerCourseForm(request.POST or None, instance=course)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'Course updated successfully.')
        return redirect('trainer_dashboard')
    return render(request, 'trainers/course_form.html', {'form': form, 'heading': 'Edit Course', 'course': course})

def _get_trainer_or_redirect(request):
    if request.user.role != 'trainer':
        messages.error(request, 'Trainer access required.')
        return redirect('dashboard')
    try:
        return request.user.trainer_profile
    except Trainer.DoesNotExist:
        messages.error(request, 'Trainer profile not found.')
        return redirect('dashboard')

@login_required
@require_POST
def update_student_progress(request, enrollment_id):
    trainer = _get_trainer_or_redirect(request)
    if not isinstance(trainer, Trainer):
        return trainer
    enrollment = get_object_or_404(Enrollment, pk=enrollment_id, course__trainer=trainer)
    try:
        progress = int(request.POST.get('progress', ''))
    except (TypeError, ValueError):
        messages.error(request, 'Progress must be a number from 0 to 100.')
        return redirect('trainer_dashboard')
    if not 0 <= progress <= 100:
        messages.error(request, 'Progress must be between 0 and 100.')
        return redirect('trainer_dashboard')
    enrollment.progress = progress
    if progress == 100 and enrollment.status == 'enrolled':
        enrollment.status = 'completed'
    elif progress < 100 and enrollment.status == 'completed':
        enrollment.status = 'enrolled'
    enrollment.save(update_fields=['progress', 'status'])
    messages.success(request, 'Student progress updated.')
    return redirect('trainer_dashboard')
