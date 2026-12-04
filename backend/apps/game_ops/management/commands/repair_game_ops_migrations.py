from __future__ import annotations

from datetime import datetime

from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import connection

CURRENT_MIGRATIONS = (
    "0001_initial",
    "0002_gameexecutionapproval",
    "0003_alter_gameexecution_status_and_more",
    "0004_gameexecution_jobs_run_id_and_more",
    "0005_gameexecutionapproval_last_notified_at_and_more",
    "0006_gameexecutiontarget_host_id_and_more",
    "0007_gameexecution_name",
)

LEGACY_MIGRATIONS = (
    "0002_rebuild_game_ops_models",
    "0003_gameproject_allowed_roles",
)

LEGACY_PROJECT_TABLE = "legacy_game_ops_project"
LEGACY_APPROVAL_TABLE = "legacy_game_ops_execution_approval"


class Command(BaseCommand):
    help = "修复旧版 game_ops 与当前版迁移编号冲突导致的混合迁移状态。" "旧表会保留为 legacy_*；空的旧审批表会直接删除。"

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="只打印修复计划，不修改数据库。",
        )
        parser.add_argument(
            "--no-migrate",
            action="store_true",
            help="只修复表名和迁移记录，不自动执行 migrate。",
        )

    def handle(self, *args, **options):
        tables = self._table_names()
        applied = self._applied_migrations(tables)

        if set(CURRENT_MIGRATIONS).issubset(applied) and "game_ops_execution" in tables:
            self.stdout.write(self.style.SUCCESS("game_ops 迁移记录已是当前版本，无需修复。"))
            return

        if not self._needs_repair(tables, applied):
            self.stdout.write("未检测到旧版 game_ops 混合迁移状态。")
            if options["dry_run"]:
                self.stdout.write("将直接执行 migrate。")
                return
            if not options["no_migrate"]:
                call_command(
                    "migrate", interactive=False, verbosity=options["verbosity"]
                )
            return

        self._print_state(tables, applied)
        plan = self._build_plan(tables)

        if options["dry_run"]:
            self.stdout.write(self.style.WARNING("修复计划（dry-run，未修改数据库）："))
            for item in plan:
                self.stdout.write(f"  - {item}")
            self.stdout.write("  - 删除 django_migrations 中 app='game_ops' 的记录")
            if not options["no_migrate"]:
                self.stdout.write("  - 执行 migrate")
            return

        self._rename_legacy_tables(tables, bool(set(applied) & set(LEGACY_MIGRATIONS)))

        with connection.cursor() as cursor:
            cursor.execute("DELETE FROM django_migrations WHERE app = %s", ["game_ops"])

        self.stdout.write(self.style.SUCCESS("已保留旧表为 legacy_*，并清理 game_ops 迁移记录。"))

        if options["no_migrate"]:
            self.stdout.write("请手动执行：python manage.py migrate")
            return

        try:
            call_command("migrate", interactive=False, verbosity=options["verbosity"])
        except Exception:
            self.stderr.write(
                "表名和迁移记录已修复，但 migrate 执行失败。" "请根据上方错误处理后重新执行：python manage.py migrate"
            )
            raise
        self.stdout.write(self.style.SUCCESS("game_ops 迁移修复完成。"))

    def _needs_repair(self, tables: set[str], applied: set[str]) -> bool:
        if "game_ops_execution" in tables:
            return False
        if "game_ops_project" in tables:
            columns = self._table_columns("game_ops_project")
            if not {"backend_config", "capabilities"}.issubset(columns):
                return True
            return bool(set(applied) & set(LEGACY_MIGRATIONS))
        return bool(applied)

    def _print_state(self, tables: set[str], applied: set[str]) -> None:
        self.stdout.write(self.style.WARNING("检测到旧版 game_ops 混合迁移状态："))
        legacy_tables = sorted(name for name in tables if name.startswith("game_ops_"))
        self.stdout.write(f"  现有表：{', '.join(legacy_tables) or '无'}")
        legacy_migrations = sorted(set(applied) & set(LEGACY_MIGRATIONS))
        if legacy_migrations:
            self.stdout.write(f"  旧版迁移记录：{', '.join(legacy_migrations)}")
        self.stdout.write("  缺少新版表：game_ops_execution 等")

    def _build_plan(self, tables: set[str]) -> list[str]:
        plan: list[str] = []
        if "game_ops_project" in tables:
            plan.append(
                f"改名 game_ops_project -> {self._unique_name(LEGACY_PROJECT_TABLE, tables)}"
            )
        if "game_ops_execution_approval" in tables:
            if self._row_count("game_ops_execution_approval") == 0:
                plan.append("删除空的 game_ops_execution_approval")
            else:
                plan.append(
                    "改名 game_ops_execution_approval -> "
                    f"{self._unique_name(LEGACY_APPROVAL_TABLE, tables)}"
                )
        plan.append("按当前模型重新创建 game_ops 表")
        return plan

    def _rename_legacy_tables(self, tables: set[str], legacy_history: bool) -> None:
        if "game_ops_project" in tables:
            columns = self._table_columns("game_ops_project")
            if {"backend_config", "capabilities"}.issubset(
                columns
            ) and not legacy_history:
                raise CommandError(
                    "game_ops_project 已是新版结构，但 game_ops_execution 缺失。"
                    "为避免覆盖数据，请人工检查后再处理。"
                )
            target = self._unique_name(LEGACY_PROJECT_TABLE, tables)
            self._rename_table("game_ops_project", target)
            tables.remove("game_ops_project")
            tables.add(target)
            self.stdout.write(f"已保留旧项目表：{target}")

        if "game_ops_execution_approval" in tables:
            if self._row_count("game_ops_execution_approval") == 0:
                self._drop_table("game_ops_execution_approval")
                tables.remove("game_ops_execution_approval")
                self.stdout.write("已删除空的 game_ops_execution_approval")
            else:
                target = self._unique_name(LEGACY_APPROVAL_TABLE, tables)
                self._rename_table("game_ops_execution_approval", target)
                tables.remove("game_ops_execution_approval")
                tables.add(target)
                self._drop_foreign_keys(target)
                self.stdout.write(f"已保留旧审批表：{target}")

    def _table_names(self) -> set[str]:
        with connection.cursor() as cursor:
            return set(connection.introspection.table_names(cursor))

    def _table_columns(self, table: str) -> set[str]:
        with connection.cursor() as cursor:
            description = connection.introspection.get_table_description(cursor, table)
        return {column.name for column in description}

    def _applied_migrations(self, tables: set[str]) -> set[str]:
        if "django_migrations" not in tables:
            return set()
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT name FROM django_migrations WHERE app = %s", ["game_ops"]
            )
            return {row[0] for row in cursor.fetchall()}

    def _rename_table(self, old: str, new: str) -> None:
        quote = connection.ops.quote_name
        with connection.cursor() as cursor:
            cursor.execute(f"ALTER TABLE {quote(old)} RENAME TO {quote(new)}")

    def _drop_table(self, table: str) -> None:
        quote = connection.ops.quote_name
        with connection.cursor() as cursor:
            cursor.execute(f"DROP TABLE {quote(table)}")

    def _row_count(self, table: str) -> int:
        quote = connection.ops.quote_name
        with connection.cursor() as cursor:
            cursor.execute(f"SELECT COUNT(*) FROM {quote(table)}")
            return cursor.fetchone()[0]

    def _drop_foreign_keys(self, table: str) -> None:
        if connection.vendor != "mysql":
            return

        quote = connection.ops.quote_name
        with connection.cursor() as cursor:
            constraints = connection.introspection.get_constraints(cursor, table)

        for name, details in constraints.items():
            if not details.get("foreign_key"):
                continue
            with connection.cursor() as cursor:
                cursor.execute(
                    f"ALTER TABLE {quote(table)} DROP FOREIGN KEY {quote(name)}"
                )

    def _unique_name(self, base: str, tables: set[str]) -> str:
        if base not in tables:
            return base

        suffix = datetime.now().strftime("%Y%m%d%H%M%S")
        candidate = f"{base}_{suffix}"
        counter = 2
        while candidate in tables:
            candidate = f"{base}_{suffix}_{counter}"
            counter += 1
        return candidate
