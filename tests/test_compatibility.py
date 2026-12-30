"""Проверка интерфейса RAC без установленной платформы и сервера."""

import subprocess
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

import raclib as rc
from raclib import errors
from raclib._shared import CommandResult

from . import make_executable, temp_dir

HELP = {
    ("--version",): "8.3.27.2490\n",
    ("help",): "Поддерживаемые режимы:\nhelp    Справка\ncluster    Кластеры\nprofile    Профили\n",
    ("help", "cluster"): """Режим:
    cluster
Команды:
    admin
        Дополнительные команды:
            register
                --auth=pwd[,os,public-key]
                --public-key=<key>
            list
        --cluster=<uuid>
            (обязательный) идентификатор
        --cluster-key-pwd=<pwd>
    list
    insert
        --ping-period=<milliseconds>
""",
    ("help", "profile"): """Parameters:
    --cluster=<uuid>
Commands:
    acl
        Additional commands:
            directory
                Additional commands:
                    update
                        --allowedRead=yes|no
                    remove
                        --alias=<URL>
                --access=list|full
        --name=<name>
""",
}


class CompatibilityTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        directory = self.enterContext(temp_dir())
        self.path = Path(directory) / "rac"
        self.path.write_text("stub")
        make_executable(self.path)
        self.client = rc.Client(self.path)
        self.help = self.enterContext(patch("raclib._compat.run_rac"))
        self.help.side_effect = lambda path, args, **kw: CommandResult(0, HELP[tuple(args)], "")
        self.run = self.enterContext(
            patch("raclib.session.run_rac", return_value=CommandResult(0, "", ""))
        )

    def test_default_does_not_probe(self):
        rc.Session(self.client).call("old command")
        self.run.assert_called_once()
        self.help.assert_not_called()
        for cls in (rc.Session, rc.AsyncSession):
            with self.assertRaises(ValueError):
                cls(self.client, compatibility="typo")

    def test_cache_and_replacement(self):
        self.assertEqual(self.client.version, "8.3.27.2490")
        self.assertEqual(self.client.version, "8.3.27.2490")
        self.assertTrue(self.client.supports("cluster"))
        self.assertTrue(self.client.supports("cluster", "list"))
        self.assertFalse(self.client.supports("cluster", "unknown"))
        self.assertFalse(self.client.supports("missing", "list"))
        self.assertEqual(self.help.call_count, 3)
        self.path.write_text("new build")
        self.assertTrue(self.client.supports("cluster", "list"))
        self.assertEqual(self.help.call_count, 5)

    def test_nested_scopes(self):
        cmd = ("profile", "acl", "directory")
        self.assertTrue(
            self.client.supports(*cmd, "update", "--name", "--cluster", "--access", "--allowedRead")
        )
        self.assertFalse(self.client.supports(*cmd, "remove", "--allowedRead"))
        self.assertFalse(self.client.supports(*cmd, "update", "--alias"))
        self.assertTrue(self.client.supports("cluster", "admin", "register", "--auth=public-key"))
        self.assertFalse(self.client.supports("cluster", "list", "--cluster-key-pwd"))

    def test_old_auth_and_new_parameter(self):
        old = (
            HELP["help", "cluster"]
            .replace(",public-key", "")
            .replace("--cluster-key-pwd", "--cluster-pwd")
        )
        with patch.dict(HELP, {("help", "cluster"): old}):
            self.assertFalse(
                self.client.supports("cluster", "admin", "register", "--auth=pwd,public-key")
            )
            self.assertFalse(self.client.supports("cluster", "admin", "list", "--cluster-key-pwd"))
            self.assertTrue(self.client.supports("cluster", "admin", "list", "--cluster-pwd"))

    def test_strict_blocks_unknown_without_secrets(self):
        session = rc.Session(self.client, compatibility="strict")
        with self.assertRaises(errors.UnsupportedCommandError):
            session.call("missing list")
        with self.assertRaises(errors.UnsupportedCommandError):
            session.call("cluster admin")
        with self.assertRaises(errors.UnsupportedParameterError) as ctx:
            session.call("cluster list --cluster-key-pwd=secret")
        self.assertNotIn("secret", str(ctx.exception))
        self.run.assert_not_called()
        rc.Cluster.list(session)
        self.assertEqual(self.run.call_args.args[1], ["localhost:1545", "cluster", "list"])

    def test_required_inherited_option_checked_only_on_execution(self):
        self.assertTrue(self.client.supports("cluster", "admin", "list"))
        session = rc.Session(self.client, compatibility="strict")
        with self.assertRaisesRegex(errors.UnsupportedParameterError, "--cluster"):
            session.call("cluster admin list")
        self.run.assert_not_called()
        rc.Cluster.Admin.list(session, "abc")
        self.run.assert_called_once()

    def test_malformed_mode_is_not_reported_as_unsupported(self):
        with (
            patch.dict(HELP, {("help", "cluster"): "unexpected output"}),
            self.assertRaises(errors.HelpError),
        ):
            self.client.supports("cluster", "list")
        self.assertTrue(self.client.supports("cluster", "list"))

    def test_warn_passes_original_argv(self):
        session = rc.Session(self.client, compatibility="warn")
        with self.assertWarnsRegex(errors.CompatibilityWarning, "--cluster"):
            session.call("cluster list --cluster=abc")
        self.assertEqual(
            self.run.call_args.args[1], ["localhost:1545", "cluster list --cluster=abc"]
        )

    def test_help_failures_are_not_cached(self):
        self.help.side_effect = [
            CommandResult(0, "unexpected", ""),
            subprocess.TimeoutExpired("rac", 1),
            CommandResult(1, "", "error"),
            CommandResult(0, HELP[("help",)], ""),
        ]
        with self.assertRaises(errors.HelpError):
            self.client.supports("cluster")
        with self.assertRaises(errors.HelpError):
            rc.Session(self.client, compatibility="strict").call("cluster list")
        self.run.assert_not_called()
        with self.assertWarns(errors.CompatibilityWarning):
            rc.Session(self.client, compatibility="warn").call("cluster list")
        self.run.assert_called_once()
        self.assertTrue(self.client.supports("cluster"))

    async def test_async_checks_before_transport(self):
        main = threading.get_ident()

        def probe(path, args, **kwargs):
            self.assertNotEqual(main, threading.get_ident())
            return CommandResult(0, HELP[tuple(args)], "")

        self.help.side_effect = probe
        with patch(
            "raclib.asynchronous.session.run_rac_async", return_value=CommandResult(0, "", "")
        ) as run:
            session = rc.AsyncSession(self.client, compatibility="strict", max_concurrency=1)
            with self.assertRaises(errors.UnsupportedParameterError):
                await session.call("cluster list --unknown=secret")
            run.assert_not_awaited()
            await rc.AsyncCluster.list(session)
            run.assert_awaited_once()
            self.assertEqual(await self.client.async_version(), "8.3.27.2490")
            self.assertTrue(await self.client.async_supports("cluster", "list"))
