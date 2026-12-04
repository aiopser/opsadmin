# Game Ops 迁移冲突修复

## 现象

执行 `python manage.py migrate` 时出现：

```text
pymysql.err.ProgrammingError: (1146, "Table 'devops.game_ops_execution' doesn't exist")
```

常见原因是同一个 `game_ops` app 里混入了两套迁移历史：

- 旧版：`0001_initial`、`0002_rebuild_game_ops_models`、`0003_gameproject_allowed_roles`
- 当前版：`0001_initial`、`0002_gameexecutionapproval`、`0003_alter_gameexecution_status_and_more`、`0004_...`、`0005_...`

旧版 `0001_initial` 已占用 `0001_initial` 这个名字，导致当前版 `0001_initial` 被跳过，新版表没有创建。

## 直接修复

当前代码的 `0004` 迁移已经内置兼容逻辑。部署新代码后直接执行：

```bash
cd /opt/devops_platform/backend
poetry run python manage.py migrate
```

迁移会：

1. 保留旧 `game_ops_project` 为 `legacy_game_ops_project`
2. 空的旧 `game_ops_execution_approval` 会删除；有数据时改名为 legacy 表
3. 清理旧版迁移记录
4. 补建当前版本缺失的 `game_ops` 表
5. 继续执行 `0004`、`0005`

迁移完成后执行：

```bash
poetry run python manage.py init_system_settings
poetry run python manage.py seed_game_ops
```

## 手动修复命令

如果 `0004` 已经被标记执行、但数据库结构仍然不完整，可以使用专用命令重建：

```bash
# 先预演
poetry run python manage.py repair_game_ops_migrations --dry-run

# 修复并自动 migrate
poetry run python manage.py repair_game_ops_migrations
```

只修复表名和迁移记录、不自动迁移：

```bash
poetry run python manage.py repair_game_ops_migrations --no-migrate
poetry run python manage.py migrate
```

## 旧表处理

默认保留为：

```text
legacy_game_ops_project
legacy_game_ops_execution_approval   # 仅当旧审批表有数据时
```

其他旧表不会冲突，保持原名：

```text
game_ops_profile
game_ops_zone_meta
game_ops_attribute_def
game_ops_project_allowed_roles
```

确认新功能稳定后，可以再手动备份并清理这些旧表。

## 注意

- 执行前请先备份数据库。
- 命令不会自动迁移旧项目数据到新版 `game_ops_project`；旧数据仍保留在 `legacy_game_ops_project`。
- 如果 `game_ops_project` 已经是新版结构但 `game_ops_execution` 缺失，手动修复命令会中止，避免误覆盖数据。
