"""Проверка команд по справке локального RAC без подключения к RAS."""

import re
import shlex
import shutil
import subprocess
import warnings
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Literal

from . import errors
from ._shared import resolve_encoding, validate_rac_path
from ._transport import run_rac

type Compatibility = Literal["off", "warn", "strict"]


@dataclass(frozen=True)
class _Option:
    spec: str
    required: bool


type _Scopes = dict[tuple[str, ...], dict[str, _Option]]


def _policy(value: Compatibility) -> Compatibility:
    if value not in ("off", "warn", "strict"):
        raise ValueError("compatibility: допустимы off, warn, strict")
    return value


def _parse_help(mode: str, text: str) -> _Scopes:
    """Сохраняет параметры на их уровне, в том числе после вложенных команд."""
    scopes: _Scopes = {(mode,): {}}
    path = (mode,)
    commands = False
    lines = text.expandtabs(4).splitlines()
    for index, line in enumerate(lines):
        word = line.strip()
        indent = len(line) - len(line.lstrip())
        if not word:
            continue
        if not indent:
            commands = word.lower() in ("команды:", "commands:")
            path = (mode,)
        elif commands and indent % 8 == 4 and re.fullmatch(r"[a-z][a-z0-9-]*", word):
            path = (*path[: 1 + indent // 8], word)
            scopes[path] = {}
        elif word.startswith("--"):
            # Ключи режима имеют отступ 4, команды 8, подкоманды 16 и т.д.
            owner = path[: 1 + indent // 8]
            key, _, spec = word.split()[0].partition("=")
            description = lines[index + 1].strip().lower() if index + 1 < len(lines) else ""
            scopes[owner][key] = _Option(
                spec, description.startswith(("(обязательный)", "(required)", "(mandatory)"))
            )
    if len(scopes) == 1:
        raise errors.HelpError(f"Не удалось распознать команды rac help {mode}")
    return scopes


@dataclass(frozen=True)
class _Probe:
    path: Path
    modified: int
    size: int
    encoding: str
    timeout: float

    def read(self, *args: str) -> str:
        try:
            result = run_rac(
                self.path,
                list(args),
                timeout=self.timeout,
                encoding=self.encoding,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except (OSError, subprocess.TimeoutExpired, LookupError) as exc:
            raise errors.HelpError(f"Не удалось выполнить rac {' '.join(args)}") from exc
        if result.returncode or not result.stdout.strip():
            raise errors.HelpError(f"Нет ответа rac {' '.join(args)} (код {result.returncode})")
        return result.stdout

    def check(self, parts: tuple[str, ...], *, query: bool = False) -> None:
        if parts in (("--version",), ("--help",), ("-v",), ("-h",), ("-?",)):
            return
        path = tuple(arg for arg in parts if not arg.startswith("-"))
        options = [arg.partition("=") for arg in parts if arg.startswith("-")]
        if not query and any(
            key.endswith(("-pwd", "-password", "-permission-code")) and not eq
            for key, eq, _ in options
        ):
            raise errors.UnsupportedParameterError("Ожидается параметр RAC вида --ключ=значение")
        if not path or not all(re.fullmatch(r"[a-z][a-z0-9-]*", s) for s in path):
            raise errors.UnsupportedCommandError("Не удалось определить команду RAC")
        mode = path[0]
        label = " ".join(path)
        if mode not in _modes(self):
            raise errors.UnsupportedCommandError(f"В справке RAC отсутствует режим {mode}")
        if mode == "help":
            if not options and (len(path) == 1 or (len(path) == 2 and path[1] in _modes(self))):
                return
            raise errors.UnsupportedCommandError("Неизвестная команда справки RAC")
        if query and len(path) == 1 and not options:
            return
        scopes = _scopes(self, mode)
        if path not in scopes or (
            not query and any(len(k) > len(path) and k[: len(path)] == path for k in scopes)
        ):
            raise errors.UnsupportedCommandError(f"В справке RAC нет такой команды режима {mode}")
        available = {}
        for i in range(1, len(path) + 1):
            available.update(scopes[path[:i]])
        unknown = []
        for key, _, value in options:
            if key not in available:
                unknown.append(key if re.fullmatch(r"--[\w-]+", key) else "<?>")
            elif (
                key == "--auth"
                and "public-key" in value.split(",")
                and "public-key" not in available[key].spec
            ):
                unknown.append("--auth (public-key)")
        if unknown:
            raise errors.UnsupportedParameterError(
                f"Справка RAC для {label} не предусматривает: {', '.join(unknown)}"
            )

        if not query:
            present = {key for key, _, _ in options}
            missing = [key for key, opt in available.items() if opt.required and key not in present]
            if missing:
                raise errors.UnsupportedParameterError(
                    f"Справка RAC для {label} требует: {', '.join(missing)}"
                )

    def supports(self, parts: tuple[str, ...]) -> bool:
        try:
            self.check(parts, query=True)
        except (errors.UnsupportedCommandError, errors.UnsupportedParameterError):
            return False
        return True


def _probe(path: Path, encoding: str | None = None, timeout: float | None = None) -> _Probe:
    validate_rac_path(path)
    if path.parent == Path("."):
        path = Path(shutil.which(str(path)) or path)
    path = path.resolve()
    stat = path.stat()
    return _Probe(
        path,
        stat.st_mtime_ns,
        stat.st_size,
        resolve_encoding(encoding),
        min(timeout, 30) if timeout is not None else 30,
    )


# Ограниченный кеш по фактическому файлу, а не по номеру релиза. Ошибки не кешируются.
@lru_cache(maxsize=32)
def _version(probe: _Probe) -> str:
    match = re.search(r"\b\d+\.\d+\.\d+\.\d+\b", probe.read("--version"))
    if not match:
        raise errors.HelpError("Не удалось определить версию RAC")
    return match[0]


@lru_cache(maxsize=32)
def _modes(probe: _Probe) -> frozenset[str]:
    modes = frozenset(re.findall(r"^([a-z][a-z0-9-]*)[ \t]+", probe.read("help"), re.M))
    if not modes - {"help"}:
        raise errors.HelpError("Не удалось распознать список режимов rac help")
    return modes


@lru_cache(maxsize=128)
def _scopes(probe: _Probe, mode: str) -> _Scopes:
    return _parse_help(mode, probe.read("help", mode))


def _check(
    path: Path, args: list[str], policy: Compatibility, encoding: str, timeout: float | None
) -> None:
    try:
        if len(args) == 1:
            try:
                args = shlex.split(args[0])
            except ValueError:
                raise errors.UnsupportedCommandError("Не удалось разобрать строку RAC") from None
        _probe(path, encoding, timeout).check(tuple(args))
    except errors.CompatibilityError as exc:
        if policy == "strict":
            raise
        warnings.warn(str(exc), errors.CompatibilityWarning, stacklevel=3)
