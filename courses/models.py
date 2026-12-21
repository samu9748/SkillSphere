
from django.db import models
from django.db.models import F, Q
from django.utils import timezone
from django.core.validators import MinValueValidator, MaxValueValidator


class Course(models.Model):

    STATUS_CHOICES = [
        ('active', 'Active'),
        ('inactive', 'Inactive'),
        ('upcoming', 'Upcoming'),
    ]

    course_id = models.CharField(max_length=20, unique=True)
    course_name = models.CharField(max_length=200)
    description = models.TextField()
    duration = models.CharField(max_length=100)
    fees = models.DecimalField(max_digits=10, decimal_places=2)

    trainer = models.ForeignKey(
        'trainers.Trainer',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='courses'
    )

    start_date = models.DateField()
    end_date = models.DateField()

    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default='upcoming'
    )

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['course_name']
        constraints = [
            models.CheckConstraint(condition=Q(fees__gte=0), name='course_fees_nonnegative'),
            models.CheckConstraint(condition=Q(end_date__gte=F('start_date')), name='course_end_after_start'),
        ]

    def __str__(self):
        return self.course_name


class Enrollment(models.Model):

    ENROLLMENT_STATUS = [
        ('enrolled', 'Enrolled'),
        ('completed', 'Completed'),
        ('cancelled', 'Cancelled'),
    ]

    student = models.ForeignKey(
        'students.Student',
        on_delete=models.CASCADE,
        related_name='enrollments'
    )

    course = models.ForeignKey(
        Course,
        on_delete=models.CASCADE,
        related_name='enrollments'
    )

    enrollment_date = models.DateField(default=timezone.localdate)

    status = models.CharField(
        max_length=20,
        choices=ENROLLMENT_STATUS,
        default='enrolled'
    )

    progress = models.PositiveSmallIntegerField(
        default=0,
        validators=[
            MinValueValidator(0),
            MaxValueValidator(100)
        ]
    )

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-enrollment_date']
        constraints = [
            models.UniqueConstraint(
                fields=['student', 'course'],
                name='unique_student_course_enrollment'
            ),
            models.CheckConstraint(
                condition=Q(progress__gte=0, progress__lte=100),
                name='enrollment_progress_0_100'
            ),
        ]

    def __str__(self):
        return f"{self.student.full_name} - {self.course.course_name}"
