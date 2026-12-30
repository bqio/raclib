"""Сверка аргументов sync и async API с локальной справкой RAC.

python tools/audit_rac_help.py --check
python tools/audit_rac_help.py --rac PATH1 --rac PATH2 --check

Утилита запускается только для чтения версии и справки. Методы библиотеки
получают сессию-заглушку. Одна сборка может не знать параметры другой.
"""

from __future__ import annotations

import argparse
import asyncio
import inspect
import shutil
import sys
from pathlib import Path

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import raclib as rc
from raclib._compat import _modes, _probe, _scopes

type Commands = dict[str, set[str]]


def find_rac(explicit: str | None) -> Path | None:
    """Ищет исполняемый файл ``rac``."""
    if explicit:
        path = Path(explicit)
        return path if path.exists() else None
    found = shutil.which("rac") or shutil.which("rac.exe")
    if found:
        return Path(found)
    # Типовые каталоги установки 1С.
    for root in (r"C:\Program Files\1cv8", r"C:\Program Files (x86)\1cv8"):
        base = Path(root)
        if not base.is_dir():
            continue
        for version in sorted(base.iterdir(), reverse=True):
            candidate = version / "bin" / "rac.exe"
            if candidate.exists():
                return candidate
    return None


def documented(rac: Path) -> Commands:
    """Собирает конечные команды с параметрами всех родительских уровней."""
    probe = _probe(rac)
    result = {}
    for mode in sorted(_modes(probe) - {"help"}):
        scopes = _scopes(probe, mode)
        parents = {path[:-1] for path in scopes}
        for path in scopes.keys() - parents:
            flags = set().union(*(scopes[path[:i]] for i in range(1, len(path) + 1)))
            result[" ".join(path)] = flags - {"--help", "--version"}
    return result


class _Recorder:
    """Записывает команду без транспорта. Ответ подходит и методам создания."""

    def __init__(self):
        self.args = []

    def exec(self, command):
        self.args = command.args
        return rc.RawOutput("cluster : c\nrule : r\nserver : s\ninfobase : i")

    def call(self, command):
        self.args = command.args

    async def async_exec(self, command):
        return self.exec(command)

    async def async_call(self, command):
        self.call(command)


def _methods(cls):
    for member in vars(cls).values():
        if inspect.isclass(member) and member.__module__ == cls.__module__:
            yield from _methods(member)
        elif isinstance(member, staticmethod):
            yield member.__func__


async def implemented(*, asynchronous: bool = False) -> Commands:
    """Вызывает публичные методы на заглушке, включая взаимоисключающие флаги."""
    result = {}
    prefix = "raclib.asynchronous.cmd." if asynchronous else "raclib.cmd."
    for name in rc.__all__:
        cls = getattr(rc, name)
        if not inspect.isclass(cls) or not cls.__module__.startswith(prefix):
            continue
        for method in _methods(cls):
            params = inspect.signature(method).parameters
            values = {k: True for k in params if k != "session"}
            variants = [values]
            if "full" in params and "partial" in params:
                variants = [dict(values, full=False), dict(values, partial=False)]
            for kwargs in variants:
                recorder = _Recorder()
                if asynchronous:
                    await method(recorder, **kwargs)
                else:
                    method(recorder, **kwargs)
                command = " ".join(x for x in recorder.args if not x.startswith("--"))
                keys = [x.partition("=")[0] for x in recorder.args if x.startswith("--")]
                if not command:
                    raise ValueError(f"Некорректная команда {method.__qualname__}: {keys}")
                # У profile acl допустимы два --name для профиля и его элемента.
                result.setdefault(command, set()).update(keys)
    return result


def missing(expected: Commands, actual: Commands) -> list[str]:
    """Показывает отсутствующие команды, в том числе команды без ключей."""
    problems = []
    for cmd, keys in sorted(expected.items()):
        if cmd not in actual:
            problems.append(f"{cmd}: отсутствует команда")
        elif diff := keys - actual[cmd]:
            problems.append(f"{cmd}: нет {', '.join(sorted(diff))}")
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rac", action="append", help="путь к rac, можно повторять")
    parser.add_argument("--check", action="store_true", help="код 1 при неполном покрытии")
    args = parser.parse_args(argv)
    sync = asyncio.run(implemented())
    asynchronous = asyncio.run(implemented(asynchronous=True))
    failed = False
    for path in args.rac or [None]:
        rac = find_rac(path)
        if not rac:
            print(f"rac не найден: {path or 'укажите --rac'}", file=sys.stderr)
            return 2
        expected = documented(rac)
        print(f"RAC {rc.Client(rac).version} ({rac})")
        for label, commands in (("sync", sync), ("async", asynchronous)):
            problems = missing(expected, commands)
            covered = sum(len(keys & commands.get(cmd, set())) for cmd, keys in expected.items())
            print(
                f"{label}: команд {len(expected.keys() & commands.keys())}/{len(expected)}, "
                f"параметров по командам {covered}/{sum(map(len, expected.values()))}"
            )
            if problems:
                failed = True
                print("\n".join(problems), file=sys.stderr)
    return int(failed and args.check)


if __name__ == "__main__":
    raise SystemExit(main())
