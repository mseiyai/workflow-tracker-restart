import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import unittest
from unittest.mock import Mock, patch

from sqlalchemy import create_engine
from sqlalchemy.dialects.postgresql.psycopg import PGDialect_psycopg

import api
import compose_target


ROOT = Path(__file__).resolve().parent
CREDENTIALS = {"POSTGRES_USER": "sample_role", "POSTGRES_PASSWORD": "sample:@/?#%$"}


class ComposeTargetTests(unittest.TestCase):
    def test_connection_arguments_preserve_literal_credentials(self):
        with patch.dict(os.environ, CREDENTIALS, clear=True):
            args, kwargs = PGDialect_psycopg().create_connect_args(
                compose_target.compose_database_url()
            )
        self.assertEqual(args, [])
        self.assertEqual(kwargs, {
            "host": "db",
            "port": 5432,
            "dbname": "workflow_tracker_restart_lesson9",
            "user": CREDENTIALS["POSTGRES_USER"],
            "password": CREDENTIALS["POSTGRES_PASSWORD"],
        })

    def test_missing_or_empty_credentials(self):
        for name in CREDENTIALS:
            for value in (None, ""):
                env = dict(CREDENTIALS)
                if value is None:
                    del env[name]
                else:
                    env[name] = value
                with self.subTest(name=name, value=value), patch.dict(os.environ, env, clear=True):
                    with self.assertRaisesRegex(RuntimeError, name):
                        compose_target.compose_database_url()

    def test_connection_overrides_are_rejected(self):
        for name in ("PGHOSTADDR", "PGSERVICE", "PGOPTIONS", "PGPASSWORD", "DATABASE_URL"):
            with self.subTest(name=name), patch.dict(
                os.environ, {**CREDENTIALS, name: "synthetic"}, clear=True
            ):
                with self.assertRaisesRegex(RuntimeError, name):
                    compose_target.compose_database_url()

    def test_live_target_requires_all_expected_properties(self):
        connection = Mock()
        query_result = connection.execute.return_value.one
        query_result.return_value = (compose_target.DATABASE, 5432, 160012, True)
        compose_target.verify_compose_target(connection)
        for reported in (
            ("other_database", 5432, 160012, True),
            (compose_target.DATABASE, 5433, 160012, True),
            (compose_target.DATABASE, 5432, 170001, True),
            (compose_target.DATABASE, 5432, 160012, False),
        ):
            with self.subTest(reported=reported):
                query_result.return_value = reported
                with self.assertRaisesRegex(RuntimeError, "Unexpected Compose target"):
                    compose_target.verify_compose_target(connection)

    def test_migration_does_not_configure_alembic_after_failed_live_check(self):
        engine = create_engine("sqlite://")
        self.addCleanup(engine.dispose)
        with (
            patch.dict(os.environ, CREDENTIALS, clear=True),
            patch.object(compose_target, "create_engine", return_value=engine),
            patch.object(compose_target, "verify_compose_target", side_effect=RuntimeError("wrong target")) as verify,
            patch("alembic.context.is_offline_mode", return_value=False),
            patch("alembic.context.configure", create=True) as configure,
        ):
            with self.assertRaisesRegex(RuntimeError, "wrong target"):
                runpy.run_path(str(ROOT / "migrations_compose" / "env.py"))
            configure.assert_not_called()
            self.assertTrue(verify.call_args.args[0].closed)

    def test_runtime_mode_is_explicit(self):
        with (
            patch.object(api, "create_verified_engine") as local,
            patch.object(api, "create_compose_engine") as compose,
            patch.dict(os.environ, CREDENTIALS, clear=True),
        ):
            self.assertIs(api.create_runtime_engine(), local.return_value)
            local.assert_called_once_with(api.APP_TARGET)
            with patch.dict(os.environ, {"WORKFLOW_TRACKER_MODE": "compose"}):
                self.assertIs(api.create_runtime_engine(), compose.return_value)
            compose.assert_called_once_with()
            for mode in ("", "Compose", "test"):
                with self.subTest(mode=mode), patch.dict(os.environ, {"WORKFLOW_TRACKER_MODE": mode}):
                    with self.assertRaisesRegex(RuntimeError, "WORKFLOW_TRACKER_MODE"):
                        api.create_runtime_engine()
            self.assertEqual(local.call_count, 1)
            self.assertEqual(compose.call_count, 1)


@unittest.skipUnless(shutil.which("docker"), "Docker CLI is unavailable")
class ComposeConfigTests(unittest.TestCase):
    def config(self, credentials):
        env = {"PATH": os.environ["PATH"], **credentials}
        return subprocess.run(
            ["docker", "compose", "--env-file", "/dev/null", "--project-name",
             "lesson9-config-test", "config", "--format", "json"],
            cwd=ROOT, env=env, capture_output=True, text=True, timeout=15,
        )

    def test_startup_order_and_network_exposure(self):
        result = self.config(CREDENTIALS)
        self.assertEqual(result.returncode, 0, result.stderr)
        config = json.loads(result.stdout)
        db, migrate, api_service = (config["services"][name] for name in ("db", "migrate", "api"))
        self.assertEqual(db["image"], "postgres:16")
        self.assertEqual(db["environment"]["POSTGRES_DB"], compose_target.DATABASE)
        self.assertFalse(db.get("ports"))
        self.assertIn("127.0.0.1", " ".join(db["healthcheck"]["test"]))
        self.assertEqual(db["volumes"][0]["source"], "postgres-data")
        self.assertEqual(db["volumes"][0]["target"], "/var/lib/postgresql/data")
        self.assertIn("postgres-data", config["volumes"])
        self.assertEqual(migrate["image"], api_service["image"])
        self.assertEqual(migrate["depends_on"]["db"]["condition"], "service_healthy")
        self.assertEqual(api_service["depends_on"]["migrate"]["condition"], "service_completed_successfully")
        self.assertEqual(migrate["command"][-2:], ["upgrade", "head"])
        self.assertEqual(api_service["environment"]["WORKFLOW_TRACKER_MODE"], "compose")
        self.assertEqual([(p["host_ip"], p["published"], p["target"]) for p in api_service["ports"]],
                         [("127.0.0.1", "8001", 8001)])

    def test_compose_requires_both_credentials(self):
        for name in CREDENTIALS:
            with self.subTest(name=name):
                result = self.config({key: value for key, value in CREDENTIALS.items() if key != name})
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(f"Set {name}", result.stderr)
