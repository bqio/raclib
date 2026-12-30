"""Блокировки, удерживаемые сеансами.

Соответствует разделу ``rac lock``."""

from __future__ import annotations

from ..._shared import RacRecord
from ...cmd.command import Arg, Command
from ..session import AsyncSession


class AsyncLock:
    """Блокировки, удерживаемые сеансами.
    """
    @staticmethod
    async def list(
        session: AsyncSession,
        cluster: str,
        infobase: str | None = None,
        connection: str | None = None,
        infobase_session: str | None = None,
        cluster_user: str | None = None,
        cluster_pwd: str | None = None,
        *,
        cluster_key: str | None = None,
        cluster_key_pwd: str | None = None,
    ) -> list[RacRecord]:
        """Возвращает список блокировок, удерживаемых сеансами.

        Список можно сузить по информационной базе, соединению или сеансу.

        Args:
            cluster: Идентификатор (UUID) кластера.
            infobase: Идентификатор (UUID) информационной базы.
            connection: Идентификатор соединения.
            infobase_session: Номер сеанса информационной базы.
            cluster_user: Имя администратора кластера.
            cluster_pwd: Пароль администратора кластера.
            cluster_key: Путь к приватному ключу администратора кластера.
            cluster_key_pwd: Пароль приватного ключа администратора кластера.

        Returns:
            list[dict[str, str | int]]: записи RAC. Пустой список, если RAC ничего не вернул.

        :raises raclib.errors.RACNotFoundError: файл ``rac`` не найден или не может быть запущен.
        :raises raclib.errors.RACTimeoutError: RAC не ответил за ``timeout`` секунд, заданный в сессии.
        :raises raclib.errors.UnknownError: RAC вернул ошибку, которой нет в таблице соответствий ``raclib.errors``.
        """
        return (await session.async_exec(
            Command(
                Arg("lock"),
                Arg(cluster, "--cluster={}"),
                Arg(cluster_user, "--cluster-user={}"),
                Arg(cluster_pwd, "--cluster-pwd={}"),
                Arg(cluster_key, "--cluster-key={}"),
                Arg(cluster_key_pwd, "--cluster-key-pwd={}"),
                Arg("list"),
                Arg(infobase, "--infobase={}"),
                Arg(connection, "--connection={}"),
                Arg(infobase_session, "--session={}"),
            )
        )).to_list()
