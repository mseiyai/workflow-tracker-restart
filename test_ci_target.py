import os
import runpy
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from sqlalchemy import create_engine
from sqlalchemy.dialects.postgresql.psycopg import PGDialect_psycopg

import ci_target


ROOT = Path(__file__).resolve().parent
CI_ENV = {
    "CI": "true",
    "GITHUB_ACTIONS": "true",
    "WORKFLOW_TRACKER_TEST_TARGET": "ci",
}


class CiTargetTests(unittest.TestCase):
    def test_connection_arguments_are_fixed_and_synthetic(self):
        with patch.dict(os.environ, CI_ENV, clear=True):
            args, kwargs = PGDialect_psycopg().create_connect_args(
                ci_target.ci_database_url()
            )
        self.assertEqual(args, [])
        self.assertEqual(kwargs, {
            "host": "127.0.0.1",
            "port": 5432,
            "dbname": "workflow_tracker_restart_ci",
            "user": "workflow_tracker_ci",
            "password": "synthetic-ci-only-password",
        })

    def test_target_is_unavailable_outside_explicit_github_ci_mode(self):
        invalid_environments = (
            {},
            {**CI_ENV, "CI": "false"},
            {**CI_ENV, "GITHUB_ACTIONS": "false"},
            {**CI_ENV, "WORKFLOW_TRACKER_TEST_TARGET": "lesson8"},
        )
        for environment in invalid_environments:
            with self.subTest(environment=environment), patch.dict(
                os.environ, environment, clear=True
            ):
                with self.assertRaises(RuntimeError):
                    ci_target.ci_database_url()

    def test_connection_overrides_are_rejected(self):
        for name in ("PGHOST", "PGPASSWORD", "PGSERVICE", "DATABASE_URL"):
            with self.subTest(name=name), patch.dict(
                os.environ, {**CI_ENV, name: "synthetic"}, clear=True
            ):
                with self.assertRaisesRegex(RuntimeError, name):
                    ci_target.ci_database_url()

    def test_live_target_requires_every_expected_property(self):
        connection = Mock()
        result = connection.execute.return_value.one
        result.return_value = (
            ci_target.CI_TARGET.database,
            ci_target.USER,
            5432,
            160012,
            True,
        )
        ci_target.verify_ci_target(connection)
        for reported in (
            ("other_database", ci_target.USER, 5432, 160012, True),
            (ci_target.CI_TARGET.database, "other_role", 5432, 160012, True),
            (ci_target.CI_TARGET.database, ci_target.USER, 5433, 160012, True),
            (ci_target.CI_TARGET.database, ci_target.USER, 5432, 170001, True),
            (ci_target.CI_TARGET.database, ci_target.USER, 5432, 160012, False),
        ):
            with self.subTest(reported=reported):
                result.return_value = reported
                with self.assertRaisesRegex(RuntimeError, "Unexpected CI target"):
                    ci_target.verify_ci_target(connection)

    def test_migrations_stop_before_alembic_on_failed_live_check(self):
        engine = create_engine("sqlite://")
        self.addCleanup(engine.dispose)
        with (
            patch.dict(os.environ, CI_ENV, clear=True),
            patch.object(ci_target, "create_engine", return_value=engine),
            patch.object(
                ci_target,
                "verify_ci_target",
                side_effect=RuntimeError("wrong target"),
            ) as verify,
            patch("alembic.context.is_offline_mode", return_value=False),
            patch("alembic.context.configure", create=True) as configure,
        ):
            with self.assertRaisesRegex(RuntimeError, "wrong target"):
                runpy.run_path(str(ROOT / "migrations_ci" / "env.py"))
            configure.assert_not_called()
            self.assertTrue(verify.call_args.args[0].closed)
