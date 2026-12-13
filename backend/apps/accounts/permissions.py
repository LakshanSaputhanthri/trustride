from rest_framework.permissions import BasePermission

from .models import Membership

Role = Membership.Role
ADMIN_ROLES = {Role.OWNER, Role.MANAGER}
OFFICE_ROLES = {Role.OWNER, Role.MANAGER, Role.STAFF}


class IsCompanyMember(BasePermission):
    """User has an active membership in request.company.

    Subclass and set `allowed_roles` to narrow it, or use `has_company_role(...)`.
    The membership is cached on request.membership for views to use.
    """

    allowed_roles: set | None = None
    message = "You do not have access to this company."

    def has_permission(self, request, view):
        user = request.user
        if not (user and user.is_authenticated):
            return False
        membership = user.membership_for(getattr(request, "company", None))
        if membership is None:
            return False
        if self.allowed_roles is not None and membership.role not in self.allowed_roles:
            return False
        request.membership = membership
        return True


def has_company_role(*roles):
    """Permission class factory, e.g. permission_classes = [has_company_role(*ADMIN_ROLES)]."""
    return type("HasCompanyRole", (IsCompanyMember,), {"allowed_roles": set(roles)})
