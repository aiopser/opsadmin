from django.db import migrations


def hide_command_menus(apps, schema_editor):
    menu = apps.get_model("permission", "Menu")
    menu.objects.using(schema_editor.connection.alias).filter(
        menu_group="system",
        component="view.game-ops_action",
    ).update(hidden=True)


class Migration(migrations.Migration):
    dependencies = [("permission", "0008_remove_retired_feature_entries")]
    operations = [migrations.RunPython(hide_command_menus, migrations.RunPython.noop)]
