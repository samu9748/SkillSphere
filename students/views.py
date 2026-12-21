from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods
from .forms import StudentProfileForm
from .models import Student

@login_required
@require_http_methods(['GET', 'POST'])
def edit_profile(request):
    if request.user.role != 'student':
        messages.error(request, 'Only students can edit a student profile.')
        return redirect('dashboard')
    try:
        student = request.user.student_profile
    except Student.DoesNotExist:
        messages.error(request, 'Student profile not found.')
        return redirect('dashboard')
    form = StudentProfileForm(request.POST or None, instance=student, user=request.user)
    if request.method == 'POST' and form.is_valid():
        with transaction.atomic():
            student = form.save()
            request.user.first_name = student.full_name
            request.user.email = student.email
            request.user.phone = student.phone
            request.user.save(update_fields=['first_name', 'email', 'phone'])
        messages.success(request, 'Your profile has been updated.')
        return redirect('dashboard')
    return render(request, 'students/edit_profile.html', {'form': form, 'student': student})
