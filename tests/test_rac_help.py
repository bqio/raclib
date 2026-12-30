"""Сравнение реальных аргументов обоих API с локальной справкой и эталоном CI."""

from __future__ import annotations

import asyncio
import json
import unittest

from raclib import Client
from tools import audit_rac_help as audit

from . import REPO_ROOT


class RecordedHelpTests(unittest.TestCase):
    def test_both_apis_match_union_of_five_builds(self) -> None:
        path = REPO_ROOT / "tests" / "fixtures" / "rac-options.json"
        fixture = json.loads(path.read_text(encoding="utf-8"))
        expected = {cmd: set(flags.split()) for cmd, flags in fixture.items()}
        for asynchronous in (False, True):
            with self.subTest(asynchronous=asynchronous):
                actual = asyncio.run(audit.implemented(asynchronous=asynchronous))
                self.assertEqual(audit.missing(expected, actual), [], "Неполное покрытие")
                self.assertEqual(audit.missing(actual, expected), [], "Неизвестные параметры")


RAC = audit.find_rac(None)


@unittest.skipIf(RAC is None, "Утилита RAC не установлена")
class RacHelpAuditTestCase(unittest.TestCase):
    def test_all_documented_flags_are_implemented(self) -> None:
        expected = audit.documented(RAC)
        self.assertTrue(expected)
        for asynchronous in (False, True):
            with self.subTest(asynchronous=asynchronous):
                actual = asyncio.run(audit.implemented(asynchronous=asynchronous))
                self.assertEqual(audit.missing(expected, actual), [])

    def test_client_reads_real_help(self) -> None:
        client = Client(RAC)
        self.assertRegex(client.version, r"^\d+\.\d+\.\d+\.\d+$")
        self.assertTrue(client.supports("cluster", "list"))
        self.assertTrue(client.supports("infobase", "summary", "info", "--cluster", "--infobase"))
        self.assertFalse(client.supports("infobase", "drop", "--db-pwd"))

    def test_spot_check_known_flags(self) -> None:
        # Контроль самого разбора: два параметра, которые точно есть в справке.
        server_help = audit.documented(RAC)["server insert"]
        self.assertIn("--safe-working-processes-memory-limit", server_help)
        self.assertNotIn("--safe-working-processess-memory-limit", server_help)

        infobase_help = audit.documented(RAC)["infobase drop"]
        self.assertIn("--drop-database", infobase_help)


if __name__ == "__main__":
    unittest.main()
