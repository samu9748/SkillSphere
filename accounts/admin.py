
from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from .models import CustomUser


# SkillSphere Admin Branding
admin.site.site_header = "SkillSphere Administration"
admin.site.site_title = "SkillSphere Admin Portal"
admin.site.index_title = "Welcome to SkillSphere Management System"


# Custom User Admin
@admin.register(CustomUser)
class CustomUserAdmin(UserAdmin):

    list_display = (
        'username',
        'email',
        'first_name',
        'last_name',
        'role',
        'phone',
        'is_staff',
        'is_active',
    )

    list_filter = (
        'role',
        'is_staff',
        'is_active',
    )

    search_fields = (
        'username',
        'email',
        'first_name',
        'last_name',
        'phone',
    )

    ordering = ('username',)

    fieldsets = (
        ('Login Information', {
            'fields': ('username', 'password')
        }),

        ('Personal Information', {
            'fields': (
                'first_name',
                'last_name',
                'email',
                'phone',
            )
        }),

        ('Role & Permissions', {
            'fields': (
                'role',
                'is_active',
                'is_staff',
                'is_superuser',
                'groups',
                'user_permissions',
            )
        }),

        ('Important Dates', {
            'fields': (
                'last_login',
                'date_joined',
            )
        }),
    )

    add_fieldsets = (
        ('Create New User', {
            'classes': ('wide',),
            'fields': (
                'username',
                'email',
                'first_name',
                'last_name',
                'phone',
                'role',
                'password1',
                'password2',
                'is_staff',
                'is_active',
            ),
        }),
    )
