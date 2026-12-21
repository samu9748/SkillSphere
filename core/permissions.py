from rest_framework.permissions import SAFE_METHODS, BasePermission

ALL_ROLES = frozenset({"admin", "trainer", "student"})


def effective_role(user):
    if user is None or not user.is_authenticated:
        return None
    if user.is_superuser or user.is_staff or user.role == "admin":
        return "admin"
    return user.role


def get_student(user):
    return getattr(user, "student_profile", None)


def get_trainer(user):
    return getattr(user, "trainer_profile", None)


class RolePermission(BasePermission):
    """Role matrix driven by view attributes.

    ``read_roles`` / ``write_roles`` apply to safe / unsafe methods and
    ``action_roles`` overrides them for named ViewSet actions.
    """

    message = "Your role is not allowed to perform this action."

    def has_permission(self, request, view):
        role = effective_role(request.user)
        if role is None:
            return False
        action = getattr(view, "action", None)
        action_roles = getattr(view, "action_roles", {})
        if action in action_roles:
            return role in action_roles[action]
        if request.method in SAFE_METHODS:
            return role in getattr(view, "read_roles", ALL_ROLES)
        return role in getattr(view, "write_roles", {"admin"})
