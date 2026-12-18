"""Replace the driver fee (added on top of the daily rate) with a full daily rate
for hires with a driver. Existing vehicles keep the price customers paid:
rate with driver = old daily rate + old driver fee."""

from django.db import migrations, models
from django.db.models import F


def forwards(apps, schema_editor):
    Vehicle = apps.get_model("fleet", "Vehicle")
    Vehicle.objects.exclude(driver_option="self_drive").update(
        daily_rate_with_driver_cents=F("daily_rate_cents") + F("daily_rate_with_driver_cents")
    )
    Vehicle.objects.filter(driver_option="self_drive").update(daily_rate_with_driver_cents=0)


def backwards(apps, schema_editor):
    Vehicle = apps.get_model("fleet", "Vehicle")
    for v in Vehicle.objects.exclude(driver_option="self_drive"):
        v.daily_rate_with_driver_cents = max(0, v.daily_rate_with_driver_cents - v.daily_rate_cents)
        v.save(update_fields=["daily_rate_with_driver_cents"])


class Migration(migrations.Migration):
    dependencies = [("fleet", "0001_initial")]

    operations = [
        migrations.RenameField("vehicle", "driver_fee_per_day_cents", "daily_rate_with_driver_cents"),
        migrations.RunPython(forwards, backwards),
        migrations.AlterField(
            model_name="vehicle",
            name="daily_rate_cents",
            field=models.PositiveBigIntegerField(
                default=0, help_text="Used when the customer drives.", verbose_name="Daily rate without driver"
            ),
        ),
        migrations.AlterField(
            model_name="vehicle",
            name="daily_rate_with_driver_cents",
            field=models.PositiveBigIntegerField(
                default=0, help_text="The full price per day, driver included.", verbose_name="Daily rate with driver"
            ),
        ),
    ]
