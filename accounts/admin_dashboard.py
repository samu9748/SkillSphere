from django.contrib.admin.views.decorators import staff_member_required
from django.shortcuts import render
from accounts.models import CustomUser
from courses.models import Course, Enrollment
from students.models import Student
from trainers.models import Trainer

@staff_member_required
def management_dashboard(request):
    context = {
        'total_users': CustomUser.objects.count(),
        'total_students': Student.objects.count(),
        'active_students': Student.objects.filter(is_active=True).count(),
        'total_trainers': Trainer.objects.count(),
        'active_trainers': Trainer.objects.filter(is_active=True).count(),
        'total_courses': Course.objects.count(),
        'active_courses': Course.objects.filter(status='active').count(),
        'total_enrollments': Enrollment.objects.exclude(status='cancelled').count(),
        'recent_students': Student.objects.order_by('-created_at')[:5],
        'recent_courses': Course.objects.order_by('-created_at')[:5],
    }
    return render(request, 'management/dashboard.html', context)
