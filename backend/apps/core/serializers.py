from rest_framework import serializers

from .models import TenantScopedModel


class TenantRelatedField(serializers.PrimaryKeyRelatedField):
    """A foreign-key field that only accepts rows from the request's company."""

    def get_queryset(self):
        qs = super().get_queryset()
        request = self.context.get("request")
        company = getattr(request, "company", None)
        return qs.filter(company=company) if company is not None else qs.none()


class TenantModelSerializer(serializers.ModelSerializer):
    """ModelSerializer for company data.

    - `company` is never accepted from the client (the viewset stamps it).
    - Every foreign key to another company-owned model is limited to the same company,
      so a client can't attach, say, a document to another company's vehicle.
    """

    def build_relational_field(self, field_name, relation_info):
        field_class, kwargs = super().build_relational_field(field_name, relation_info)
        model = relation_info.related_model
        if field_class is serializers.PrimaryKeyRelatedField and issubclass(model, TenantScopedModel):
            field_class = TenantRelatedField
        return field_class, kwargs

    def get_fields(self):
        fields = super().get_fields()
        fields.pop("company", None)
        return fields
