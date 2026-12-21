
from django.contrib import admin
from .models import Trainer


@admin.register(Trainer)
class TrainerAdmin(admin.ModelAdmin):

    actions = None

    list_display = (
        'trainer_id',
        'full_name',
        'email',
        'phone',
        'specialization',
        'experience',
        'is_active',
    )

    list_filter = (
        'gender',
        'specialization',
        'is_active',
    )

    search_fields = (
        'trainer_id',
        'full_name',
        'email',
        'phone',
        'specialization',
    )

    ordering = ('full_name',)
