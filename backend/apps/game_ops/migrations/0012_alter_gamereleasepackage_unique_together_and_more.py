from django.db import migrations


class Migration(migrations.Migration):
    """删除版本发布 / 发布包：任务系统模板管理是唯一的发布入口。"""

    dependencies = [
        (
            "game_ops",
            "0011_remove_gameconfigtemplate_game_ops_template_status_idx_and_more",
        ),
    ]

    operations = [
        migrations.DeleteModel(
            name="GameRelease",
        ),
        migrations.DeleteModel(
            name="GameReleasePackage",
        ),
    ]
