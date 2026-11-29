import os
import runpy
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from alembic import context
from sqlalchemy import create_engine

from lesson8_target import (
    APP_TARGET,
    TEST_TARGET,
    create_verified_engine,
    database_url,
    verify_live_target,
)


def socket_url(target):
    return f"postgresql+psycopg:///{target.database}?host=/var/run/postgresql&port=5433"


class Lesson8TargetTests(unittest.TestCase):
    def test_each_target_requires_its_own_url(self):
        for target, other in ((APP_TARGET, TEST_TARGET), (TEST_TARGET, APP_TARGET)):
            with self.subTest(target=target):
                with patch.dict(os.environ, {other.variable: socket_url(other)}, clear=True):
                    with self.assertRaisesRegex(RuntimeError, f"{target.variable} must be set"):
                        database_url(target)
                with patch.dict(os.environ, {target.variable: socket_url(target)}, clear=True):
                    self.assertEqual(database_url(target).database, target.database)
                with patch.dict(os.environ, {target.variable: socket_url(other)}, clear=True):
                    with self.assertRaises(RuntimeError):
                        database_url(target)

    def test_rejects_unsafe_urls_and_environment_overrides_before_engine_creation(self):
        valid = socket_url(TEST_TARGET)
        for url in (
            "malformed",
            valid.replace("+psycopg", ""),
            valid.replace("lesson8_test", "lesson7"),
            valid.replace(":///", "://localhost/"),
            valid.replace(":///", "://sample:synthetic@/"),
            valid.replace("/var/run/postgresql", "/tmp"),
            valid.replace("5433", "5432"),
            valid + "&port=5432",
            valid + "&host=localhost",
            valid + "&options=-csearch_path=other",
            valid + "&service=other",
        ):
            with (
                self.subTest(url=url),
                patch.dict(os.environ, {TEST_TARGET.variable: url}, clear=True),
                patch("lesson8_target.create_engine") as engine,
            ):
                with self.assertRaises(RuntimeError):
                    create_verified_engine(TEST_TARGET)
                engine.assert_not_called()

        for name in ("PGHOSTADDR", "PGSERVICE", "PGOPTIONS", "PGSERVICEFILE", "PGUSER"):
            env = {TEST_TARGET.variable: valid, name: "synthetic"}
            with self.subTest(name=name), patch.dict(os.environ, env, clear=True):
                with self.assertRaisesRegex(RuntimeError, f"Unset {name}"):
                    database_url(TEST_TARGET)

    def test_live_target_rejects_each_mismatch(self):
        for reported in (
            (APP_TARGET.database, 5433, 160016, True),
            (TEST_TARGET.database, 5432, 160016, True),
            (TEST_TARGET.database, 5433, 140023, True),
            (TEST_TARGET.database, 5433, 160016, False),
        ):
            with self.subTest(reported=reported):
                connection = Mock()
                connection.execute.return_value.one.return_value = reported
                with self.assertRaisesRegex(RuntimeError, "Unexpected Lesson 8 target"):
                    verify_live_target(connection, TEST_TARGET)

    def test_migration_never_configures_on_failed_connection_verification(self):
        # SQLite supplies a local connection object only. The live check is
        # simulated so this test can exercise engine cleanup without PostgreSQL.
        engine = create_engine("sqlite://")
        self.addCleanup(engine.dispose)
        path = Path(__file__).with_name("migrations_lesson8") / "env.py"
        with (
            patch.dict(os.environ, {TEST_TARGET.variable: socket_url(TEST_TARGET)}, clear=True),
            patch("lesson8_target.create_engine", return_value=engine),
            patch("lesson8_target.verify_live_target", side_effect=RuntimeError("wrong target")) as verify,
            patch.object(context, "get_x_argument", return_value=["target=test"], create=True),
            patch.object(context, "is_offline_mode", return_value=False, create=True),
            patch.object(context, "configure", create=True) as configure,
        ):
            with self.assertRaisesRegex(RuntimeError, "wrong target"):
                runpy.run_path(str(path))
            configure.assert_not_called()
            self.assertTrue(verify.call_args.args[0].closed)
            self.assertEqual(verify.call_args.args[1], TEST_TARGET)
