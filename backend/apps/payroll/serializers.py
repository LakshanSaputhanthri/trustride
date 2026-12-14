from django.db import transaction
from django.utils.translation import gettext_lazy as _
from rest_framework import serializers

from apps.accounts.models import Membership
from apps.core.serializers import TenantModelSerializer

from .models import Attendance, PayAllowance, PayProfile, PayrollRun, PayrollSettings, Payslip


def check_member(company, user):
    if not Membership.objects.filter(company=company, user=user).exists():
        raise serializers.ValidationError(_("Choose a person who works for this company."))
    return user


class PayrollSettingsSerializer(serializers.ModelSerializer):
    class Meta:
        model = PayrollSettings
        fields = ["epf_employee_rate", "epf_employer_rate", "etf_rate", "no_pay_divisor", "employer_epf_no"]


class AllowanceSerializer(serializers.ModelSerializer):
    id = serializers.IntegerField(required=False)

    class Meta:
        model = PayAllowance
        fields = ["id", "name", "amount_cents", "epf_applicable"]


class PayProfileSerializer(TenantModelSerializer):
    allowances = AllowanceSerializer(many=True, required=False)
    name = serializers.SerializerMethodField()
    phone = serializers.CharField(source="user.phone", read_only=True)
    role = serializers.SerializerMethodField()

    class Meta:
        model = PayProfile
        fields = [
            "id", "user", "name", "phone", "role", "designation", "basic_salary_cents", "trip_rate_cents", "day_rate_cents",
            "epf_etf", "epf_no", "bank_name", "bank_branch", "account_name", "account_no", "is_active", "notes", "allowances",
        ]

    def get_name(self, obj):
        return obj.user.full_name or obj.user.phone

    def get_role(self, obj):
        m = Membership.objects.filter(company_id=obj.company_id, user_id=obj.user_id).first()
        return m.role if m else None

    def validate_user(self, user):
        if self.instance and user.pk != self.instance.user_id:
            raise serializers.ValidationError(_("The person can't be changed."))
        user = check_member(self.context["request"].company, user)
        if not self.instance and PayProfile.objects.for_company(self.context["request"].company).filter(user=user).exists():
            raise serializers.ValidationError(_("This person already has pay details."))
        return user

    @transaction.atomic
    def create(self, validated_data):
        allowances = validated_data.pop("allowances", [])
        profile = PayProfile.objects.create(**validated_data)
        self._save_allowances(profile, allowances)
        return profile

    @transaction.atomic
    def update(self, instance, validated_data):
        allowances = validated_data.pop("allowances", None)
        for k, v in validated_data.items():
            setattr(instance, k, v)
        instance.save()
        if allowances is not None:
            self._save_allowances(instance, allowances)
        return instance

    def _save_allowances(self, profile, items):
        """Replace the allowance list with the one sent."""
        profile.allowances.all().delete()
        PayAllowance.objects.bulk_create(
            [PayAllowance(company=profile.company, profile=profile, **{k: v for k, v in a.items() if k != "id"}) for a in items]
        )


class AttendanceSerializer(serializers.ModelSerializer):
    class Meta:
        model = Attendance
        fields = ["id", "user", "date", "status", "check_in", "check_out", "note"]


class AttendanceItemSerializer(serializers.Serializer):
    user = serializers.IntegerField()
    status = serializers.ChoiceField(choices=Attendance.Status.choices)
    check_in = serializers.TimeField(required=False, allow_null=True)
    check_out = serializers.TimeField(required=False, allow_null=True)
    note = serializers.CharField(required=False, allow_blank=True, max_length=200)


class AttendanceBulkSerializer(serializers.Serializer):
    date = serializers.DateField()
    items = AttendanceItemSerializer(many=True)


class AdjustmentSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=100)
    amount_cents = serializers.IntegerField(min_value=1)
    kind = serializers.ChoiceField(choices=[("earning", "earning"), ("deduction", "deduction")])
    epf = serializers.BooleanField(default=False)


class PayslipSerializer(serializers.ModelSerializer):
    period = serializers.SerializerMethodField()
    run_status = serializers.CharField(source="run.status", read_only=True)
    company_name = serializers.CharField(source="company.name", read_only=True)
    employer_epf_no = serializers.SerializerMethodField()

    class Meta:
        model = Payslip
        exclude = ["company", "created_at", "updated_at"]

    def get_period(self, obj):
        return {"year": obj.run.year, "month": obj.run.month}

    def get_employer_epf_no(self, obj):
        return PayrollSettings.for_company(obj.company).employer_epf_no

    def to_representation(self, obj):
        data = super().to_representation(obj)
        if self.context.get("own") and data["account_no"]:
            data["account_no"] = "••••" + data["account_no"][-4:]
        return data


class PayrollRunSerializer(serializers.ModelSerializer):
    totals = serializers.SerializerMethodField()

    class Meta:
        model = PayrollRun
        fields = [
            "id", "year", "month", "status", "finalized_at", "epf_employee_rate", "epf_employer_rate", "etf_rate",
            "no_pay_divisor", "totals", "created_at",
        ]
        read_only_fields = [f for f in fields if f not in ("year", "month")]

    def get_totals(self, obj):
        from .services import run_totals

        return run_totals(obj)
