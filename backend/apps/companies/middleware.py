from django.conf import settings

from .models import Company


def tenant_slug_from_request(request):
    """X-Tenant header wins (the Next.js app calls api.<domain> and sends it);
    otherwise use the subdomain of the request host."""
    slug = request.META.get(settings.TENANT_HEADER, "").strip().lower()
    if slug:
        return slug

    host = request.get_host().split(":")[0].lower()
    root = settings.TENANT_ROOT_DOMAIN.lower()
    if host.endswith("." + root):
        sub = host[: -len(root) - 1]
        if sub and "." not in sub and sub not in settings.RESERVED_SUBDOMAINS:
            return sub
    return None


class TenantMiddleware:
    """Sets request.company to the operational Company for this request, or None.

    request.tenant is the Company whatever its status, for the few views a suspended
    company must still reach (its TrustRide invoices)."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.company = None
        request.tenant = None
        slug = tenant_slug_from_request(request)
        if slug:
            company = Company.objects.filter(slug=slug).first()
            request.tenant = company
            if company and company.is_operational:
                request.company = company
        return self.get_response(request)
