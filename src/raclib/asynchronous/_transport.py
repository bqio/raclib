"""Асинхронный транспорт, лежащий в основе библиотеки ``asyncio``.

Возвращает тот же :class:`raclib._shared.CommandResult`, что и синхронный
транспорт, поэтому обработка кода возврата и текста ошибок общая.

Модуль поддерживается вручную и **не генерируется** из синхронной ветки:
здесь нет ничего, кроме специфичного для ``asyncio`` запуска процесса.
"""

from __future__ import annotations

import asyncio
from contextlib import suppress
from pathlib import Path

from .._shared import CommandResult, decode_stream

__all__ = ["run_rac_async"]


async def run_rac_async(
    rac_path: Path | str,
    args: list[str],
    *,
    timeout: float | None = None,
    encoding: str = "utf-8",
) -> CommandResult:
    """Запускает ``rac`` и возвращает результат.

    :param timeout: предел ожидания в секундах. При превышении процесс
        принудительно завершается, чтобы не оставлять висящих ``rac``.
    :raises raclib.errors.RACTimeoutError: RAC не ответил за ``timeout`` секунд.
    """
    process = await asyncio.create_subprocess_exec(
        str(rac_path),
        *args,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    # Не отменяем чтение каналов вместе с вызывающей задачей. Если буфер
    # заполнен, wait() без дочитывания pipe может зависнуть даже после kill().
    communication = asyncio.create_task(process.communicate())
    try:
        stdout, stderr = await asyncio.wait_for(asyncio.shield(communication), timeout)
    except (TimeoutError, asyncio.CancelledError):
        if process.returncode is None:
            with suppress(ProcessLookupError):
                process.kill()
        await communication
        raise
    return CommandResult(
        returncode=process.returncode or 0,
        stdout=decode_stream(stdout, encoding),
        stderr=decode_stream(stderr, encoding),
    )
