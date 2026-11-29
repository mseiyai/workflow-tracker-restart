import os
import runpy
import unittest
from importlib import import_module
from pathlib import Path
from unittest.mock import call, patch

from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import CheckConstraint, create_engine, insert
from sqlalchemy.dialects.postgresql.psycopg import PGDialect_psycopg
from sqlalchemy.exc import IntegrityError

from migrations.lesson_target import URL_VARIABLE, lesson_database_url
from models import Task


def socket_url(database="workflow_tracker_restart_lesson7", port=5433):
    return f"postgresql+psycopg:///{database}?host=/var/run/postgresql&port={port}"


class LessonTargetTests(unittest.TestCase):
    def test_accepts_only_the_explicit_socket_target(self):
        query_url = socket_url()
        authority_url = query_url.replace(":///", "://:5433/").removesuffix("&port=5433")
        for value in (query_url, authority_url):
            with self.subTest(value=value), patch.dict(os.environ, {URL_VARIABLE: value}, clear=True):
                args, kwargs = PGDialect_psycopg().create_connect_args(lesson_database_url())
                self.assertEqual(args, [])
                self.assertEqual(kwargs, {
                    "dbname": "workflow_tracker_restart_lesson7",
                    "host": "/var/run/postgresql",
                    "port": "5433" if value == query_url else 5433,
                })

    def test_rejects_invalid_urls(self):
        valid = socket_url()
        for value in (
            "malformed",
            valid.replace("5433", "invalid"),
            valid.replace("+psycopg", "+psycopg2"),
            valid.replace(":///", "://example.invalid/"),
            valid.replace(":///", "://localhost/"),
            valid.replace(":///", "://sample@/"),
            valid.replace(":///", "://sample:synthetic@/"),
            valid.replace("/var/run/postgresql", "example.invalid"),
            valid.replace("/var/run/postgresql", "/tmp"),
            valid.replace("&port=5433", ""),
            valid.replace(":///", "://:5432/"),
            socket_url(database="sample_other_database"),
            socket_url(port=5432),
            valid + "&host=example.invalid",
            valid + "&port=5432",
            valid + "&hostaddr=192.0.2.1",
            valid + "&service=other",
            valid + "&options=-csearch_path=other",
            valid + "&password=synthetic",
        ):
            with self.subTest(value=value), patch.dict(os.environ, {URL_VARIABLE: value}, clear=True):
                with self.assertRaisesRegex(RuntimeError, "without credentials or extra options"):
                    lesson_database_url()

    def test_missing_lesson_url_ignores_generic_url(self):
        with patch.dict(os.environ, {"DATABASE_URL": socket_url()}, clear=True):
            with self.assertRaisesRegex(RuntimeError, f"{URL_VARIABLE} must be set"):
                lesson_database_url()

    def test_rejects_libpq_environment_overrides(self):
        for name in ("PGHOSTADDR", "PGSERVICE", "PGOPTIONS"):
            env = {URL_VARIABLE: socket_url(), name: "synthetic"}
            with self.subTest(name=name), patch.dict(os.environ, env, clear=True):
                with self.assertRaisesRegex(RuntimeError, f"Unset {name}"):
                    lesson_database_url()

    def test_online_migration_stops_before_configure_on_live_mismatch(self):
        for reported_target in (
            ("sample_other_database", 5433, 160016, True),
            ("workflow_tracker_restart_lesson7", 5432, 160016, True),
            ("workflow_tracker_restart_lesson7", 5433, 140023, True),
            ("workflow_tracker_restart_lesson7", 5433, 160016, False),
        ):
            with (
                self.subTest(reported_target=reported_target),
                patch.dict(os.environ, {URL_VARIABLE: socket_url()}, clear=True),
                patch("sqlalchemy.create_engine") as engine,
                patch("alembic.context.is_offline_mode", return_value=False),
                patch("alembic.context.configure", create=True) as configure,
                patch("alembic.context.run_migrations", create=True) as migrate,
            ):
                connection = engine.return_value.connect.return_value.__enter__.return_value
                connection.execute.return_value.one.return_value = reported_target
                with self.assertRaisesRegex(RuntimeError, "Unexpected migration target"):
                    runpy.run_path(str(Path(__file__).with_name("migrations") / "env.py"))
                connection.execute.assert_called_once()
                configure.assert_not_called()
                migrate.assert_not_called()


class TitleConstraintTests(unittest.TestCase):
    def test_model_title_check_rejects_blank_titles(self):
        # Supply PostgreSQL's two scalar functions to exercise the CHECK in SQLite.
        engine = create_engine("sqlite://")
        self.addCleanup(engine.dispose)
        with engine.connect() as connection:
            sqlite_connection = connection.connection.driver_connection
            sqlite_connection.create_function("btrim", 2, lambda value, chars: value.strip(chars))
            sqlite_connection.create_function("chr", 1, chr)
            Task.__table__.create(connection)
            for title in ("", "   ", "\t\t", "\n\n", "\r\r", " \t\r\n "):
                with self.subTest(title=title), self.assertRaisesRegex(
                    IntegrityError, "ck_tasks_title_not_blank"
                ):
                    connection.execute(insert(Task.__table__), {"title": title, "status": "pending"})

            for title in ("Pack sample notebooks", " \tPack sample notebooks\n", "\u00a0"):
                with self.subTest(title=title):
                    result = connection.execute(
                        insert(Task.__table__), {"title": title, "status": "pending"}
                    )
                    self.assertIsNotNone(result.inserted_primary_key[0])


class MigrationChainTests(unittest.TestCase):
    def test_revision_chain_has_one_head(self):
        config = Config(str(Path(__file__).with_name("alembic.ini")))
        scripts = ScriptDirectory.from_config(config)
        self.assertEqual(scripts.get_bases(), ["0001"])
        self.assertEqual(scripts.get_heads(), ["0002"])
        self.assertEqual(scripts.get_revision("0002").down_revision, "0001")

    def test_title_constraint_upgrade_matches_model_and_downgrade_matches_base(self):
        initial = import_module("migrations.versions.0001_create_tasks")
        followup = import_module("migrations.versions.0002_strengthen_task_title_check")
        constraint_name = "ck_tasks_title_not_blank"

        def title_check(elements):
            return next(
                str(element.sqltext) for element in elements
                if isinstance(element, CheckConstraint) and element.name == constraint_name
            )

        with patch.object(initial.op, "create_table") as create_table:
            initial.upgrade()
        original_rule = title_check(create_table.call_args.args)
        self.assertEqual(original_rule, "length(btrim(title)) > 0")

        model_rule = title_check(Task.__table__.constraints)
        self.assertNotEqual(original_rule, model_rule)
        for direction, rule in ((followup.upgrade, model_rule), (followup.downgrade, original_rule)):
            with self.subTest(direction=direction.__name__), patch.object(followup, "op") as ops:
                direction()
                self.assertEqual(ops.mock_calls, [
                    call.drop_constraint(constraint_name, "tasks", type_="check"),
                    call.create_check_constraint(constraint_name, "tasks", rule),
                ])
