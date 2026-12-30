"""Проверяемые представления основных полей записей RAC."""

from typing import TypedDict, TypeGuard

from ._shared import RacRecord


class ClusterRecord(TypedDict):
    """Основные поля кластера."""

    cluster: str
    name: str
    host: str
    port: int


class InfobaseRecord(TypedDict):
    """Идентификатор и имя информационной базы."""

    infobase: str
    name: str


class UserSessionRecord(TypedDict):
    """Сеанс пользователя и приложение."""

    session: str
    user_name: str
    app_id: str


def is_cluster(record: RacRecord) -> TypeGuard[ClusterRecord]:
    """Проверяет наличие и тип основных полей кластера."""
    return (
        isinstance(record.get("cluster"), str)
        and isinstance(record.get("name"), str)
        and isinstance(record.get("host"), str)
        and isinstance(record.get("port"), int)
    )


def is_infobase(record: RacRecord) -> TypeGuard[InfobaseRecord]:
    """Проверяет идентификатор и имя базы."""
    return isinstance(record.get("infobase"), str) and isinstance(record.get("name"), str)


def is_user_session(record: RacRecord) -> TypeGuard[UserSessionRecord]:
    """Проверяет основные поля сеанса пользователя."""
    return (
        isinstance(record.get("session"), str)
        and isinstance(record.get("user_name"), str)
        and isinstance(record.get("app_id"), str)
    )
