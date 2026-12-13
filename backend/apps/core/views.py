from django.db import IntegrityError
from django.http import FileResponse, Http404
from rest_framework import viewsets
from rest_framework.exceptions import NotFound, ValidationError

from apps.accounts.permissions import ADMIN_ROLES, OFFICE_ROLES, has_company_role


class TenantScopedViewSet(viewsets.ModelViewSet):
    """Base viewset for company data.

    - Requires a resolved company (X-Tenant header or subdomain) and an active
      membership with a role allowed for the action:
        read_roles   → list / retrieve / other GET actions
        write_roles  → create / update / POST actions
        delete_roles → destroy
    - Every query is filtered to that company; creates are stamped with it, so a client
      can never read or write another company's rows.
    """

    read_roles = OFFICE_ROLES
    write_roles = OFFICE_ROLES
    delete_roles = ADMIN_ROLES

    def get_permissions(self):
        if self.action == "destroy":
            roles = self.delete_roles
        elif self.request.method in ("GET", "HEAD", "OPTIONS"):
            roles = self.read_roles
        else:
            roles = self.write_roles
        return [has_company_role(*roles)()]

    def get_company(self):
        company = getattr(self.request, "company", None)
        if company is None:
            raise NotFound("Company not found.")
        return company

    def get_queryset(self):
        return super().get_queryset().for_company(self.get_company())

    def perform_create(self, serializer):
        serializer.save(company=self.get_company())

    def perform_destroy(self, instance):
        try:
            instance.delete()
        except IntegrityError as exc:  # e.g. a PROTECT foreign key
            raise ValidationError({"detail": "This record is in use and cannot be deleted."}) from exc


def serve_private_file(field_file):
    """Stream a private upload after the caller has checked permissions."""
    if not field_file:
        raise Http404("No file.")
    try:
        handle = field_file.open("rb")
    except FileNotFoundError as exc:
        raise Http404("File missing.") from exc
    return FileResponse(handle, as_attachment=False, filename=field_file.name.rsplit("/", 1)[-1])


def as_drf_error(exc):
    """Convert a Django ValidationError from a service function into a DRF 400."""
    return ValidationError(exc.message_dict if hasattr(exc, "error_dict") else exc.messages)


class ServiceErrors:
    """Context manager: `with ServiceErrors(): service_call()` turns Django
    ValidationErrors into DRF 400 responses."""

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        from django.core.exceptions import ValidationError as DjangoValidationError

        if exc_type is not None and issubclass(exc_type, DjangoValidationError):
            raise as_drf_error(exc) from exc
        return False
