import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("consul", "0003_consultemplatefile_last_deploy_run_remotefileread")
    ]

    operations = [
        migrations.AddField(
            model_name="consultemplatefile",
            name="kv_connection",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="template_files",
                to="consul.consulconnection",
            ),
        ),
        migrations.AddField(
            model_name="consultemplatefile",
            name="kv_key",
            field=models.CharField(blank=True, default="", max_length=512),
        ),
        migrations.AddField(
            model_name="consultemplatefile",
            name="rendered_path",
            field=models.CharField(blank=True, default="", max_length=512),
        ),
        migrations.AddField(
            model_name="consultemplatefile",
            name="reload_target",
            field=models.CharField(blank=True, default="", max_length=255),
        ),
    ]
