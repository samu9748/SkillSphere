from django.contrib import admin, messages

from .models import AuditLog, Notification


class SoftDeleteAdmin(admin.ModelAdmin):
    """Shows soft-deleted rows too and offers a restore action."""

    list_filter = ("is_deleted",)
    actions = ["restore_selected"]

    def get_queryset(self, request):
        qs = self.model.all_objects.all()
        ordering = self.get_ordering(request)
        return qs.order_by(*ordering) if ordering else qs

    @admin.action(description="Restore selected (undo soft delete)")
    def restore_selected(self, request, queryset):
        count = queryset.update(is_deleted=False, deleted_at=None)
        self.message_user(request, f"Restored {count} record(s).", messages.SUCCESS)


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ("created_at", "user", "action", "model_label", "object_id", "object_repr")
    list_filter = ("action", "model_label")
    search_fields = ("object_repr", "object_id", "user__username")
    readonly_fields = [f.name for f in AuditLog._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ("user", "title", "kind", "is_read", "created_at")
    list_filter = ("kind", "is_read")
    search_fields = ("title", "user__username")
