"""Общие для синхронной и асинхронной веток примитивы.

Модуль внутренний (подчёркивание в имени), но переиспользуется
сгенерированным асинхронным деревом, чтобы у обеих веток был ровно один
источник правды для разбора вывода RAC и для разбора сообщений об ошибках.
"""

from __future__ import annotations

import asyncio
import logging
import re
import shutil
import stat
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import TypeVar

T = TypeVar("T")

#: Одна запись вывода RAC: ключи с подчёркиваниями вместо дефисов, числовые
#: значения приведены к ``int``. Используется в аннотациях методов команд и
#: попадает в справочник API.
type RacRecord = dict[str, str | int]

__all__ = [
    "Client",
    "CommandResult",
    "RACInvocationError",
    "RACNotFoundError",
    "RACTimeoutError",
    "RacRecord",
    "RawOutput",
    "b2ana",
    "b2da",
    "b2of",
    "b2yn",
    "any2b",
    "decode_stream",
    "default_encoding",
    "dict_entry_count",
    "get_array_chunks",
    "resolve_encoding",
    "to_record",
    "to_records",
    "validate_rac_path",
]

#: Локаль RAC: "ключ : значение". Разделитель — первое двоеточие в строке,
#: поэтому значения, содержащие двоеточие (например строки соединения с БД),
#: разбираются корректно.
LIST_DICT_REGEX = r"^\s*(.+?)\s*:\s?(.*)$"

#: Разделитель строк, который RAC использует для многострочных значений.
LINE_CONTINUATION_PREFIX = "-"

#: Символы, в которые разворачиваются экранированные последовательности.
#: Применяются только к значениям, начинающимся с ``"``.
_ESCAPES = ((r"\"", '"'), (r"\n", "\n"), (r"\r", "\r"), (r"\t", "\t"), (r"\\", "\\"))


def default_encoding() -> str:
    """Кодировка вывода RAC по умолчанию для текущей платформы.

    ``cp866`` — то, что отдаёт ``rac.exe`` на Windows. На остальных платформах
    вывод идёт в UTF-8, и жёсткое декодирование cp866 превращало бы русские
    ключи в мусор, полностью ломая разбор.
    """
    return "cp866" if sys.platform == "win32" else "utf-8"


def resolve_encoding(encoding: str | None) -> str:
    """Подставляет кодировку платформы, если явная не задана."""
    return encoding or default_encoding()


def b2yn(b: bool | None) -> str | None:
    match b:
        case True:
            return "yes"
        case False:
            return "no"
        case None:
            return None


def b2of(b: bool | None) -> str | None:
    match b:
        case True:
            return "on"
        case False:
            return "off"
        case None:
            return None


def b2da(b: bool | None) -> str | None:
    match b:
        case True:
            return "allow"
        case False:
            return "deny"
        case None:
            return None


def b2ana(b: bool | None) -> str | None:
    match b:
        case True:
            return "analyze"
        case False:
            return "not-analyze"
        case None:
            return None


def any2b(an: str | int) -> bool | str | int:
    match an:
        case "yes":
            return True
        case "no":
            return False
        case "on":
            return True
        case "off":
            return False
        case "allow":
            return True
        case "deny":
            return False
        case "analyze":
            return True
        case "not-analyze":
            return False
        case _:
            return an


def get_array_chunks(arr: list[tuple[str, str]], n: int) -> list[list[tuple[str, str]]]:
    """Режет список на куски по ``n`` элементов.

    Устаревшая утилита: ``RawOutput`` больше не разбивает записи по количеству
    свойств. Оставлена для обратной совместимости.
    """
    if n <= 0:
        raise ValueError(f"Размер куска должен быть положительным, получено: {n}")
    return [arr[i : i + n] for i in range(0, len(arr), n)]


def dict_entry_count(lines: list[str]) -> int:
    """Число строк до первой пустой.

    Устаревшая утилита, оставлена для обратной совместимости. Новый разбор
    записей от неё не зависит.
    """
    return next((i for i, line in enumerate(lines) if line == ""), len(lines))


def _unescape(value: str) -> str:
    if not value.startswith('"'):
        return value
    for escaped, real in _ESCAPES:
        value = value.replace(escaped, real)
    return value


_LOGGER = logging.getLogger("raclib")
_SECRET = re.compile(r"(?i)(?:^|[-_])(?:pwd|password|permission[-_]code|token|secret)$")


def _debug(args: list[str], output: str | None = None) -> None:
    """Маскирует параметры до отправки в logging или на консоль."""
    safe = []
    secrets = []
    hide_next = False
    for arg in args:
        key, sep, value = arg.partition("=")
        if hide_next:
            secrets.append(arg)
            safe.append("***")
            hide_next = False
        elif _SECRET.search(key) and key.startswith("--") and " " not in key:
            hide_next = not sep
            secrets.append(value)
            safe.append(key + "=***" if sep else key)
        elif re.search(r"(?i)--[\w-]*(?:pwd|password|permission-code|token|secret)\b", arg):
            # Произвольная строка команды может содержать несколько параметров.
            safe.append("***")
            if output is not None:
                output = "***"
        else:
            safe.append(arg)
    if output is None:
        message = str(safe)
    else:
        message = output
        for secret in sorted(filter(None, secrets), key=len, reverse=True):
            message = message.replace(secret, "***")
        message = re.sub(
            r"(?im)(?<!\w)((?:[\w-]+[-_])?(?:pwd|password|permission[-_]code|token|secret)\s*[:=]).*",
            r"\1***", message,
        )
    if _LOGGER.isEnabledFor(logging.DEBUG) and _LOGGER.hasHandlers():
        _LOGGER.debug("%s", message)
    else:
        print("[DEBUG]", message)


def _parse_value(raw: str, preserve_quoted_numbers: bool) -> str | int:
    """Приводит тип только после сборки всех строк значения."""
    raw = raw.strip()
    quoted = raw.startswith('"')
    value = _unescape(raw).removeprefix('"').removesuffix('"')
    if value.isdecimal() and not (quoted and preserve_quoted_numbers):
        return int(value)
    return value


def to_records(output: str, *, preserve_quoted_numbers: bool = False) -> list[RacRecord]:
    """Разделяет записи по пустым строкам или по повтору ключа без разделителя."""
    records: list[RacRecord] = []
    current: dict[str, str] = {}
    last_key: str | None = None

    def flush() -> None:
        if current:
            records.append({
                key: _parse_value(value, preserve_quoted_numbers)
                for key, value in current.items()
            })
            current.clear()

    for line in output.splitlines():
        if not line.strip():
            flush()
            last_key = None
            continue
        if line.lstrip().startswith(LINE_CONTINUATION_PREFIX):
            if last_key is not None:
                continuation = line.lstrip()[1:].strip()
                previous = current[last_key].removesuffix('"')
                current[last_key] = previous + " " + continuation.removeprefix('"')
            continue
        match = re.match(LIST_DICT_REGEX, line)
        if match is None:
            continue
        key = match.group(1).replace("-", "_")
        if key in current:
            flush()
        current[key] = match.group(2).strip()
        last_key = key
    flush()
    return records


def to_record(output: str, *, preserve_quoted_numbers: bool = False) -> RacRecord:
    """Разбирает вывод RAC в одну запись (последнюю, как и раньше)."""
    records = to_records(output, preserve_quoted_numbers=preserve_quoted_numbers)
    return records[-1] if records else {}


class RawOutput:
    """Результат RAC. preserve_quoted_numbers сохраняет числа в кавычках как строки."""

    def __init__(self, output: str, *, preserve_quoted_numbers: bool = False) -> None:
        self.output = output
        self.preserve_quoted_numbers = preserve_quoted_numbers

    def to_str(self) -> str:
        return self.output.strip()

    def to_dict(self) -> dict[str, str | int]:
        return to_record(self.output, preserve_quoted_numbers=self.preserve_quoted_numbers)

    def to_dataclass(self, dc: type[T]) -> T:
        return dc(**self.to_dict())

    def to_list_of_dataclass(self, dc: type[T]) -> list[T]:
        return [dc(**entry) for entry in self.to_list()]

    def to_list(self) -> list[dict[str, str | int]]:
        return to_records(self.output, preserve_quoted_numbers=self.preserve_quoted_numbers)


class Client:
    """Путь к исполняемому файлу ``rac``."""

    def __init__(self, rac_path: Path | str):
        self.rac_path = Path(rac_path).expanduser()

    @property
    def version(self) -> str:
        """Полный номер сборки локальной утилиты из rac --version."""
        from ._compat import _probe, _version

        return _version(_probe(self.rac_path))

    def supports(self, *parts: str) -> bool:
        """Проверяет режим, команду или её ключи, например supports("cluster", "list")."""
        from ._compat import _probe

        return _probe(self.rac_path).supports(parts)

    async def async_version(self) -> str:
        """Получает версию локального RAC без блокировки цикла событий."""
        return await asyncio.to_thread(lambda: self.version)

    async def async_supports(self, *parts: str) -> bool:
        """Проверяет поддержку команды без блокировки цикла событий."""
        return await asyncio.to_thread(self.supports, *parts)


class RACNotFoundError(FileNotFoundError):
    """Исполняемый файл ``rac`` не найден.

    Историческое имя, используется в публичном API.
    """

    def __init__(self, message: str | None = None):
        super().__init__(message or "RAC CLI not found. Check client params")


class RACInvocationError(RACNotFoundError):
    """``rac`` найден, но запустить его нельзя: каталог, нет прав и т.п."""


class RACTimeoutError(TimeoutError):
    """RAC не ответил за отведённое время."""

    def __init__(self, timeout: float):
        super().__init__(
            f"RAC не ответил за {timeout} с. "
            "Проверьте доступность сервера администрирования "
            "или увеличьте значение timeout"
        )


def validate_rac_path(rac_path: Path | str) -> None:
    """Проверяет, что путь указывает на исполняемый файл ``rac``.

    Вызывается лениво, при первом запуске команды, чтобы ``Client`` можно было
    создавать до того, как каталог с 1С появится в системе.

    :raises RACNotFoundError: путь не найден или непригоден для запуска.
    """
    path = Path(rac_path).expanduser()
    resolved = shutil.which(str(path)) if not path.parent.name else None
    candidate = Path(resolved) if resolved else path

    if not resolved and not candidate.exists():
        raise RACInvocationError(f"Исполняемый файл RAC не найден по пути: {candidate}")
    if candidate.is_dir():
        raise RACInvocationError(
            f"По пути {candidate} находится каталог, а не исполняемый файл RAC"
        )
    if candidate.is_file() and not _is_executable(candidate):
        raise RACInvocationError(
            f"Файл {candidate} не является исполняемым. Проверьте права доступа"
        )


def _is_executable(path: Path) -> bool:
    if sys.platform == "win32":
        # На Windows бит исполнения не используется, достаточно существования
        # файла: отсутствие PE-заголовка отловит сама ОС при запуске.
        return True
    return bool(path.stat().st_mode & (stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH))


@dataclass(frozen=True)
class CommandResult:
    """Нормализованный результат запуска процесса.

    Нужен, чтобы у синхронного и асинхронного транспорта был одинаковый
    интерфейс и общая логика обработки ошибок.
    """

    returncode: int
    stdout: str
    stderr: str


def decode_stream(raw: bytes | str, encoding: str) -> str:
    """Приводит stdout/stderr к тексту в нужной кодировке."""
    if isinstance(raw, bytes):
        return raw.decode(encoding=encoding, errors="replace")
    return raw
