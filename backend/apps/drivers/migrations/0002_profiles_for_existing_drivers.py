from django.db import migrations


def create_profiles(apps, schema_editor):
    """Drivers added before this app existed get an empty profile so they show in the list."""
    Membership = apps.get_model("accounts", "Membership")
    DriverProfile = apps.get_model("drivers", "DriverProfile")
    for m in Membership.objects.filter(role="driver"):
        DriverProfile.objects.get_or_create(company_id=m.company_id, user_id=m.user_id)


class Migration(migrations.Migration):
    dependencies = [("drivers", "0001_initial"), ("accounts", "0001_initial")]
    operations = [migrations.RunPython(create_profiles, migrations.RunPython.noop)]
