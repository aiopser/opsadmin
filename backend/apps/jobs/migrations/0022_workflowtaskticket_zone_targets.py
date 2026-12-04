from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("jobs", "0021_execution_request_key")]
    operations = [
        migrations.AddField(
            model_name="workflowtaskticket",
            name="zone_targets",
            field=models.JSONField(blank=True, default=dict),
        ),
    ]
