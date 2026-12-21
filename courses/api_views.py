from rest_framework import generics, permissions
from rest_framework.exceptions import PermissionDenied
from .models import Course
from trainers.models import Trainer
from .serializers import CourseSerializer

class CourseAPIListCreate(generics.ListCreateAPIView):
    serializer_class = CourseSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        user = self.request.user
        qs = Course.objects.select_related('trainer')
        if user.is_staff or user.role == 'admin':
            return qs
        if user.role == 'trainer':
            try:
                return qs.filter(trainer=user.trainer_profile)
            except Trainer.DoesNotExist:
                return qs.none()
        return qs.filter(status='active')

    def perform_create(self, serializer):
        user = self.request.user
        if user.is_staff or user.role == 'admin':
            serializer.save()
            return
        if user.role != 'trainer':
            raise PermissionDenied('Only trainers and administrators can create courses.')
        try:
            trainer = user.trainer_profile
        except Trainer.DoesNotExist:
            raise PermissionDenied('Trainer profile is required to create courses.')
        serializer.save(trainer=trainer)

class CourseAPIDetail(generics.RetrieveUpdateDestroyAPIView):
    serializer_class = CourseSerializer
    permission_classes = [permissions.IsAuthenticated]
    queryset = Course.objects.select_related('trainer')

    def get_object(self):
        obj = super().get_object()
        user = self.request.user
        if user.is_staff or user.role == 'admin':
            return obj
        if user.role == 'trainer' and obj.trainer_id:
            try:
                if obj.trainer.user_id == user.id:
                    return obj
            except Trainer.DoesNotExist:
                pass
        if self.request.method in permissions.SAFE_METHODS and (user.role == 'student' and obj.status == 'active'):
            return obj
        raise PermissionDenied('You do not have permission to access this course.')

    def perform_update(self, serializer):
        user = self.request.user
        if not (user.is_staff or user.role in ('admin', 'trainer')):
            raise PermissionDenied('Only trainers and administrators can update courses.')
        serializer.save()

    def perform_destroy(self, instance):
        user = self.request.user
        if not (user.is_staff or user.role == 'admin'):
            raise PermissionDenied('Only administrators can delete courses.')
        instance.delete()
