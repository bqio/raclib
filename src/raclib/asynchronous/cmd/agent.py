"""Агент кластера и его администраторы.

Соответствует разделу ``rac agent``."""

from __future__ import annotations

from ..._shared import RacRecord
from ...cmd.command import Arg, Command
from ...utils import b2yn
from ..session import AsyncSession


class AsyncAgent:
    """Агент кластера и его администраторы.
    """
    class Admin:
        """Администраторы агента кластера.
        """
        @staticmethod
        async def list(
            session: AsyncSession,
            agent_user: str | None = None,
            agent_pwd: str | None = None,
            *,
            agent_key: str | None = None,
            agent_key_pwd: str | None = None,
        ) -> list[RacRecord]:
            """Возвращает список администраторов агента кластера.

            Args:
                agent_user: Имя администратора агента кластера.
                agent_pwd: Пароль администратора агента кластера.
                agent_key: Путь к приватному ключу администратора агента.
                agent_key_pwd: Пароль приватного ключа администратора агента.

            Returns:
                list[dict[str, str | int]]: записи RAC. Пустой список, если RAC ничего не вернул.

            :raises raclib.errors.RACNotFoundError: файл ``rac`` не найден или не может быть запущен.
            :raises raclib.errors.RACTimeoutError: RAC не ответил за ``timeout`` секунд, заданный в сессии.
            :raises raclib.errors.UnknownError: RAC вернул ошибку, которой нет в таблице соответствий ``raclib.errors``.
            """
            return (await session.async_exec(
                Command(
                    Arg("agent"),
                    Arg(agent_user, "--agent-user={}"),
                    Arg(agent_pwd, "--agent-pwd={}"),
                    Arg(agent_key, "--agent-key={}"),
                    Arg(agent_key_pwd, "--agent-key-pwd={}"),
                    Arg("admin"),
                    Arg("list"),
                )
            )).to_list()

        @staticmethod
        async def register(
            session: AsyncSession,
            name: str,
            pwd: str | None = None,
            auth: str = "pwd",
            descr: str | None = None,
            os_user: str | None = None,
            agent_user: str | None = None,
            agent_pwd: str | None = None,
            *,
            agent_key: str | None = None,
            agent_key_pwd: str | None = None,
            public_key: str | None = None,
            password_auth_from_localhost_only: bool | None = None,
        ) -> None:
            """Регистрирует администратора агента кластера.

            После регистрации администратор сможет подключаться к агенту и управлять его рабочими процессами.

            Args:
                name: Имя администратора.
                pwd: Пароль администратора.
                auth: Способы аутентификации через запятую (pwd, os, public-key при поддержке RAC).
                descr: Произвольное описание.
                os_user: Имя пользователя операционной системы при ``auth="os"``.
                agent_user: Имя администратора агента кластера.
                agent_pwd: Пароль администратора агента кластера.
                agent_key: Путь к приватному ключу администратора агента.
                agent_key_pwd: Пароль приватного ключа администратора агента.
                public_key: Публичный ключ регистрируемого администратора.
                password_auth_from_localhost_only: Разрешать вход по паролю только с локального компьютера.

            Returns:
                None

            :raises raclib.errors.RACNotFoundError: файл ``rac`` не найден или не может быть запущен.
            :raises raclib.errors.RACTimeoutError: RAC не ответил за ``timeout`` секунд, заданный в сессии.
            :raises raclib.errors.UnknownError: RAC вернул ошибку, которой нет в таблице соответствий ``raclib.errors``.
            """
            return await session.async_call(
                Command(
                    Arg("agent"),
                    Arg(agent_user, "--agent-user={}"),
                    Arg(agent_pwd, "--agent-pwd={}"),
                    Arg(agent_key, "--agent-key={}"),
                    Arg(agent_key_pwd, "--agent-key-pwd={}"),
                    Arg("admin"),
                    Arg("register"),
                    Arg(name, "--name={}"),
                    Arg(pwd, "--pwd={}"),
                    Arg(descr, "--descr={}"),
                    Arg(auth, "--auth={}"),
                    Arg(os_user, "--os-user={}"),
                    Arg(public_key, "--public-key={}"),
                    Arg(b2yn(password_auth_from_localhost_only), "--password-auth-from-localhost-only={}"),
                )
            )

        @staticmethod
        async def remove(
            session: AsyncSession,
            name: str,
            agent_user: str | None = None,
            agent_pwd: str | None = None,
            *,
            agent_key: str | None = None,
            agent_key_pwd: str | None = None,
        ) -> None:
            """Удаляет администратора агента кластера.

            Args:
                name: Имя администратора.
                agent_user: Имя администратора агента кластера.
                agent_pwd: Пароль администратора агента кластера.
                agent_key: Путь к приватному ключу администратора агента.
                agent_key_pwd: Пароль приватного ключа администратора агента.

            Returns:
                None

            :raises raclib.errors.RACNotFoundError: файл ``rac`` не найден или не может быть запущен.
            :raises raclib.errors.RACTimeoutError: RAC не ответил за ``timeout`` секунд, заданный в сессии.
            :raises raclib.errors.UnknownError: RAC вернул ошибку, которой нет в таблице соответствий ``raclib.errors``.
            """
            return await session.async_call(
                Command(
                    Arg("agent"),
                    Arg(agent_user, "--agent-user={}"),
                    Arg(agent_pwd, "--agent-pwd={}"),
                    Arg(agent_key, "--agent-key={}"),
                    Arg(agent_key_pwd, "--agent-key-pwd={}"),
                    Arg("admin"),
                    Arg("remove"),
                    Arg(name, "--name={}"),
                ),
            )

    @staticmethod
    async def version(
        session: AsyncSession,
        *,
        agent_user: str | None = None,
        agent_pwd: str | None = None,
        agent_key: str | None = None,
        agent_key_pwd: str | None = None,
    ) -> str:
        """Возвращает версию агента кластера вместе с версией RAC.

        Args:
            agent_user: Имя администратора агента кластера.
            agent_pwd: Пароль администратора агента кластера.
            agent_key: Путь к приватному ключу администратора агента.
            agent_key_pwd: Пароль приватного ключа администратора агента.

        Returns:
            str: вывод RAC без завершающих пробельных символов.

        :raises raclib.errors.RACNotFoundError: файл ``rac`` не найден или не может быть запущен.
        :raises raclib.errors.RACTimeoutError: RAC не ответил за ``timeout`` секунд, заданный в сессии.
        :raises raclib.errors.UnknownError: RAC вернул ошибку, которой нет в таблице соответствий ``raclib.errors``.
        """
        return (await session.async_exec(
            Command(
                Arg("agent"),
                Arg(agent_user, "--agent-user={}"),
                Arg(agent_pwd, "--agent-pwd={}"),
                Arg(agent_key, "--agent-key={}"),
                Arg(agent_key_pwd, "--agent-key-pwd={}"),
                Arg("version"),
            )
        )).to_str()
