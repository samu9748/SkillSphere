from rest_framework import serializers
from .models import Course

class CourseSerializer(serializers.ModelSerializer):
    trainer_name = serializers.CharField(source='trainer.full_name', read_only=True)
    class Meta:
        model = Course
        fields = ['id', 'course_id', 'course_name', 'description', 'duration', 'fees', 'trainer', 'trainer_name', 'start_date', 'end_date', 'status', 'created_at']
        read_only_fields = ['id', 'trainer', 'trainer_name', 'created_at']
