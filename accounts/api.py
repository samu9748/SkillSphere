"""Auth-related REST endpoints: JWT login (email or username), register, me, password, logout, photo."""
import logging

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core import signing
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.mail import send_mail
from django.db import IntegrityError, transaction
from django.urls import reverse
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenObtainPairView

from core.permissions import effective_role
from students.models import Student
from trainers.models import Trainer

User = get_user_model()
logger = logging.getLogger(__name__)


class UserSerializer(serializers.ModelSerializer):
    role = serializers.SerializerMethodField()
    student_id = serializers.SerializerMethodField()
    trainer_id = serializers.SerializerMethodField()
    photo = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ["id", "username", "email", "first_name", "phone", "role", "student_id", "trainer_id", "photo"]

    def get_role(self, user) -> str | None:
        return effective_role(user)

    def get_student_id(self, user) -> int | None:
        profile = getattr(user, "student_profile", None)
        return profile.id if profile else None

    def get_trainer_id(self, user) -> int | None:
        profile = getattr(user, "trainer_profile", None)
        return profile.id if profile else None

    def get_photo(self, user) -> str | None:
        photo = getattr(user, "photo", None)
        return photo.image.url if photo and photo.image else None


class SkillSphereTokenSerializer(TokenObtainPairSerializer):
    """Accepts ``username`` or ``email`` and returns the user profile with the tokens."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields[self.username_field].required = False
        self.fields["email"] = serializers.EmailField(required=False, write_only=True)

    @classmethod
    def get_token(cls, user):
        token = super().get_token(user)
        token["role"] = effective_role(user)
        token["name"] = user.first_name or user.username
        return token

    def validate(self, attrs):
        email = attrs.pop("email", None)
        if not attrs.get(self.username_field):
            if not email:
                raise serializers.ValidationError({"username": "Provide a username or an email."})
            match = User.objects.filter(email__iexact=email).first()
            attrs[self.username_field] = match.get_username() if match else email
        data = super().validate(attrs)
        data["user"] = UserSerializer(self.user).data
        return data


class SkillSphereTokenView(TokenObtainPairView):
    serializer_class = SkillSphereTokenSerializer
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "auth"


class RegisterSerializer(serializers.Serializer):
    role = serializers.ChoiceField(choices=["student", "trainer"])
    full_name = serializers.CharField(max_length=100)
    email = serializers.EmailField()
    phone = serializers.RegexField(r"^\d{10}$", error_messages={"invalid": "Enter a valid 10 digit phone number."})
    password = serializers.CharField(write_only=True, style={"input_type": "password"})
    gender = serializers.ChoiceField(choices=Student.GENDER_CHOICES)
    address = serializers.CharField(max_length=500)
    qualification = serializers.CharField(max_length=150)
    date_of_birth = serializers.DateField(required=False)          # students
    specialization = serializers.CharField(max_length=100, required=False)  # trainers
    experience = serializers.IntegerField(min_value=0, required=False)
    joining_date = serializers.DateField(required=False)

    def validate_email(self, value):
        value = value.strip().lower()
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError("Email already registered.")
        return value

    def validate(self, attrs):
        role = attrs["role"]
        required = ["date_of_birth"] if role == "student" else ["specialization", "experience", "joining_date"]
        missing = {f: "This field is required." for f in required if attrs.get(f) in (None, "")}
        if missing:
            raise serializers.ValidationError(missing)
        today = timezone.localdate()
        if role == "student" and attrs["date_of_birth"] >= today:
            raise serializers.ValidationError({"date_of_birth": "Date of birth must be in the past."})
        if role == "trainer" and attrs["joining_date"] > today:
            raise serializers.ValidationError({"joining_date": "Joining date cannot be in the future."})
        candidate = User(username=attrs["email"].split("@")[0], email=attrs["email"],
                         first_name=attrs["full_name"], role=role)
        try:
            validate_password(attrs["password"], user=candidate)
        except DjangoValidationError as exc:
            raise serializers.ValidationError({"password": list(exc.messages)})
        return attrs


def _unique_username(base):
    username, n = base, 1
    while User.objects.filter(username__iexact=username).exists():
        n += 1
        username = f"{base}{n}"
    return username


@extend_schema(request=RegisterSerializer, responses={201: None})
class RegisterView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "auth"

    def post(self, request, **kwargs):
        from accounts.views import _next_profile_id
        ser = RegisterSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        d = ser.validated_data
        try:
            with transaction.atomic():
                user = User.objects.create_user(
                    username=_unique_username(d["email"].split("@")[0]), email=d["email"], password=d["password"],
                    first_name=d["full_name"], phone=d["phone"], role=d["role"], is_active=False)
                if d["role"] == "student":
                    Student.objects.create(
                        user=user, student_id=_next_profile_id(Student, "student_id", "ST"), full_name=d["full_name"],
                        email=d["email"], phone=d["phone"], gender=d["gender"], date_of_birth=d["date_of_birth"],
                        address=d["address"], qualification=d["qualification"], enrollment_date=timezone.localdate())
                else:
                    Trainer.objects.create(
                        user=user, trainer_id=_next_profile_id(Trainer, "trainer_id", "TR"), full_name=d["full_name"],
                        email=d["email"], phone=d["phone"], gender=d["gender"], specialization=d["specialization"],
                        qualification=d["qualification"], experience=d["experience"],
                        joining_date=d["joining_date"], address=d["address"])
        except IntegrityError:
            return Response({"detail": "An account with these details already exists."}, status=status.HTTP_409_CONFLICT)
        token = signing.dumps(user.pk, salt="skillsphere.email-verification")
        url = request.build_absolute_uri(reverse("verify_email", kwargs={"token": token}))
        try:
            send_mail("Verify your SkillSphere email",
                      f"Hello {d['full_name']},\n\nVerify your email: {url}\n\nThis link expires in 48 hours.",
                      None, [d["email"]], fail_silently=False)
        except Exception:
            logger.exception("verification email failed")
        return Response({"detail": "Account created. Check your email to verify it before logging in."},
                        status=status.HTTP_201_CREATED)


@extend_schema(responses=UserSerializer)
class MeView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, **kwargs):
        return Response(UserSerializer(request.user).data)


class ChangePasswordSerializer(serializers.Serializer):
    old_password = serializers.CharField(write_only=True)
    new_password = serializers.CharField(write_only=True)


@extend_schema(request=ChangePasswordSerializer, responses={200: None})
class ChangePasswordView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "auth"

    def post(self, request, **kwargs):
        ser = ChangePasswordSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        if not request.user.check_password(ser.validated_data["old_password"]):
            return Response({"old_password": ["Incorrect password."]}, status=status.HTTP_400_BAD_REQUEST)
        try:
            validate_password(ser.validated_data["new_password"], user=request.user)
        except DjangoValidationError as exc:
            return Response({"new_password": list(exc.messages)}, status=status.HTTP_400_BAD_REQUEST)
        request.user.set_password(ser.validated_data["new_password"])
        request.user.save(update_fields=["password"])
        return Response({"detail": "Password changed."})


class LogoutSerializer(serializers.Serializer):
    refresh = serializers.CharField()


@extend_schema(request=LogoutSerializer, responses={204: None})
class LogoutView(APIView):
    """Blacklist the refresh token so it can no longer be used."""
    permission_classes = [IsAuthenticated]

    def post(self, request, **kwargs):
        try:
            RefreshToken(request.data.get("refresh", "")).blacklist()
        except TokenError:
            return Response({"detail": "Invalid or expired refresh token."}, status=status.HTTP_400_BAD_REQUEST)
        return Response(status=status.HTTP_204_NO_CONTENT)


class PhotoSerializer(serializers.ModelSerializer):
    class Meta:
        from erp.models import ProfilePhoto
        model = ProfilePhoto
        fields = ["image", "updated_at"]
        read_only_fields = ["updated_at"]


@extend_schema(request=PhotoSerializer, responses=PhotoSerializer)
class PhotoView(APIView):
    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser]

    def get(self, request, **kwargs):
        photo = getattr(request.user, "photo", None)
        if photo is None:
            return Response({"detail": "No photo uploaded."}, status=status.HTTP_404_NOT_FOUND)
        return Response(PhotoSerializer(photo, context={"request": request}).data)

    def put(self, request, **kwargs):
        from erp.models import ProfilePhoto
        photo = getattr(request.user, "photo", None) or ProfilePhoto(user=request.user)
        old_name = photo.image.name if photo.pk and photo.image else None
        ser = PhotoSerializer(photo, data=request.data, context={"request": request})
        ser.is_valid(raise_exception=True)
        ser.save(user=request.user)
        if old_name and old_name != photo.image.name:
            photo.image.storage.delete(old_name)
        return Response(PhotoSerializer(photo, context={"request": request}).data)

    def delete(self, request, **kwargs):
        photo = getattr(request.user, "photo", None)
        if photo is not None:
            photo.image.delete(save=False)
            photo.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
