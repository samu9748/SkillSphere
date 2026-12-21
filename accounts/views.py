import logging
from datetime import date

from django.contrib import messages
from django.contrib.auth import authenticate, get_user_model, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.password_validation import validate_password
from django.core.mail import send_mail
from django.core import signing
from django.urls import reverse
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import IntegrityError, transaction
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from courses.models import Course, Enrollment
from students.models import Student
from trainers.models import Trainer

User = get_user_model()
logger = logging.getLogger(__name__)


def _next_profile_id(model, field_name, prefix):
    """Generate the next available human-readable profile ID."""
    number = model.objects.count() + 1
    while model.objects.filter(**{field_name: f"{prefix}{number:03d}"}).exists():
        number += 1
    return f"{prefix}{number:03d}"


def signup_view(request):
    if request.user.is_authenticated:
        return redirect("dashboard")

    if request.method == "POST":
        full_name = request.POST.get("full_name", "").strip()
        email = request.POST.get("email", "").strip().lower()
        phone = request.POST.get("phone", "").strip()
        role = request.POST.get("role", "").strip()
        password = request.POST.get("password", "")
        confirm_password = request.POST.get("confirm_password", "")

        if not all([full_name, email, phone, role, password, confirm_password]):
            messages.error(request, "Please fill all required fields.")
            return redirect("signup")
        if len(full_name) > 100:
            messages.error(request, "Name must be 100 characters or fewer.")
            return redirect("signup")
        if len(phone) != 10 or not phone.isdigit():
            messages.error(request, "Please enter a valid 10 digit phone number.")
            return redirect("signup")
        if role not in ("student", "trainer"):
            messages.error(request, "Please select a valid role.")
            return redirect("signup")
        if password != confirm_password:
            messages.error(request, "Passwords do not match.")
            return redirect("signup")

        try:
            validate_email(email)
        except ValidationError:
            messages.error(request, "Please enter a valid email address.")
            return redirect("signup")

        if User.objects.filter(email__iexact=email).exists():
            messages.error(request, "Email already registered.")
            return redirect("signup")

        username = email.split("@", 1)[0]
        if User.objects.filter(username__iexact=username).exists():
            messages.error(request, "An account with this email username already exists.")
            return redirect("signup")

        profile_data = {}
        if role == "student":
            gender = request.POST.get("gender", "")
            dob_raw = request.POST.get("date_of_birth", "")
            address = request.POST.get("address", "").strip()
            qualification = request.POST.get("qualification", "").strip()
            if gender not in dict(Student.GENDER_CHOICES) or not all(
                [dob_raw, address, qualification]
            ):
                messages.error(request, "Please complete all valid Student Details.")
                return redirect("signup")
            try:
                dob = date.fromisoformat(dob_raw)
            except (TypeError, ValueError):
                messages.error(request, "Please enter a valid date of birth.")
                return redirect("signup")
            if dob >= timezone.localdate():
                messages.error(request, "Date of birth must be in the past.")
                return redirect("signup")
            if len(qualification) > 150:
                messages.error(request, "Qualification must be 150 characters or fewer.")
                return redirect("signup")
            profile_data = {
                "gender": gender,
                "date_of_birth": dob,
                "address": address,
                "qualification": qualification,
            }
        else:
            gender = request.POST.get("trainer_gender", "")
            specialization = request.POST.get("specialization", "").strip()
            qualification = request.POST.get("trainer_qualification", "").strip()
            experience_raw = request.POST.get("experience", "0").strip()
            joining_raw = request.POST.get("joining_date", "").strip()
            address = request.POST.get("trainer_address", "").strip()
            if gender not in dict(Trainer.GENDER_CHOICES) or not all(
                [specialization, qualification, joining_raw, address]
            ):
                messages.error(request, "Please complete all valid Trainer Details.")
                return redirect("signup")
            try:
                experience = int(experience_raw)
                joining_date = date.fromisoformat(joining_raw)
            except (TypeError, ValueError):
                messages.error(request, "Please enter valid trainer experience and joining date.")
                return redirect("signup")
            if experience < 0 or joining_date > timezone.localdate():
                messages.error(request, "Experience cannot be negative and joining date cannot be in the future.")
                return redirect("signup")
            profile_data = {
                "gender": gender,
                "specialization": specialization,
                "qualification": qualification,
                "experience": experience,
                "joining_date": joining_date,
                "address": address,
            }

        candidate_user = User(
            username=username,
            email=email,
            first_name=full_name,
            phone=phone,
            role=role,
        )
        try:
            validate_password(password, user=candidate_user)
        except ValidationError as exc:
            for error in exc.messages:
                messages.error(request, error)
            return redirect("signup")

        try:
            with transaction.atomic():
                user = User.objects.create_user(
                    username=username,
                    email=email,
                    password=password,
                    first_name=full_name,
                    phone=phone,
                    role=role,
                    is_active=False,
                )
                if role == "student":
                    Student.objects.create(
                        user=user,
                        student_id=_next_profile_id(Student, "student_id", "ST"),
                        full_name=full_name,
                        email=email,
                        phone=phone,
                        enrollment_date=timezone.localdate(),
                        is_active=True,
                        **profile_data,
                    )
                else:
                    Trainer.objects.create(
                        user=user,
                        trainer_id=_next_profile_id(Trainer, "trainer_id", "TR"),
                        full_name=full_name,
                        email=email,
                        phone=phone,
                        is_active=True,
                        **profile_data,
                    )
        except IntegrityError:
            messages.error(request, "An account or profile with these details already exists.")
            return redirect("signup")
        except Exception:
            logger.exception("Unexpected error during SkillSphere signup.")
            messages.error(request, "Signup could not be completed. Please try again.")
            return redirect("signup")

        verification_token = signing.dumps(user.pk, salt="skillsphere.email-verification")
        verification_url = request.build_absolute_uri(
            reverse("verify_email", kwargs={"token": verification_token})
        )
        try:
            send_mail(
                subject="Verify your SkillSphere email",
                message=(
                    f"Hello {full_name},\n\nPlease verify your email address by opening this link:\n"
                    f"{verification_url}\n\nThis link expires in 48 hours."
                ),
                from_email=None,
                recipient_list=[email],
                fail_silently=False,
            )
            messages.success(request, "Account created. Check your email (or development server console) to verify it before logging in.")
        except Exception:
            logger.exception("SkillSphere verification email could not be sent.")
            messages.error(request, "Account created but verification email could not be sent. Contact the administrator to resend it.")
        return redirect("login")

    return render(request, "signup.html")



def verify_email(request, token):
    try:
        user_id = signing.loads(token, salt="skillsphere.email-verification", max_age=60 * 60 * 48)
        user = User.objects.get(pk=user_id)
    except (signing.BadSignature, signing.SignatureExpired, User.DoesNotExist, ValueError, TypeError):
        messages.error(request, "This verification link is invalid or has expired.")
        return redirect("login")
    if user.is_active:
        messages.info(request, "Your email address is already verified. Please login.")
    else:
        user.is_active = True
        user.save(update_fields=["is_active"])
        messages.success(request, "Email verified successfully. You can now login.")
    return redirect("login")

def login_view(request):
    if request.user.is_authenticated:
        return redirect("dashboard")

    if request.method == "POST":
        email = request.POST.get("email", "").strip().lower()
        password = request.POST.get("password", "")
        try:
            user_obj = User.objects.get(email__iexact=email)
            user = authenticate(request, username=user_obj.username, password=password)
        except User.DoesNotExist:
            user = None

        if user is not None:
            login(request, user)
            return redirect("dashboard")
        unverified = (
            "user_obj" in locals()
            and not user_obj.is_active
            and user_obj.check_password(password)
        )
        if unverified:
            messages.error(request, "Please verify your email address using the link we sent you before logging in.")
        else:
            messages.error(request, "Invalid email or password.")

    return render(request, "login.html")


@login_required
@require_POST
def logout_view(request):
    logout(request)
    return redirect("login")


@login_required
def dashboard_view(request):
    if request.user.is_staff or request.user.is_superuser:
        return redirect("management_dashboard")
    if request.user.role == "trainer":
        return redirect("trainer_dashboard")
    if request.user.role == "admin":
        if request.user.is_staff:
            return redirect("management_dashboard")
        messages.error(request, "Admin access is not enabled for this account.")
        return redirect("login")

    try:
        student = request.user.student_profile
    except Student.DoesNotExist:
        messages.error(request, "Student profile not found. Please contact the administrator.")
        return redirect("login")

    enrollments = Enrollment.objects.filter(student=student).select_related(
        "course", "course__trainer"
    )
    enrolled_course_ids = enrollments.exclude(status="cancelled").values_list(
        "course_id", flat=True
    )
    other_courses = Course.objects.filter(status="active").exclude(
        id__in=enrolled_course_ids
    ).select_related("trainer")

    context = {
        "student": student,
        "enrollments": enrollments,
        "other_courses": other_courses,
        "total_courses": enrollments.filter(status="enrolled").count(),
        "completed_courses": enrollments.filter(status="completed").count(),
    }
    return render(request, "dashboard.html", context)
