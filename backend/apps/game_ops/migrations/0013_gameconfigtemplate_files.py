from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("game_ops", "0012_alter_gamereleasepackage_unique_together_and_more"),
    ]
    operations = [
        migrations.AddField(
            model_name="gameconfigtemplate",
            name="files",
            field=models.JSONField(blank=True, default=list, verbose_name="文件清单"),
        )
    ]
