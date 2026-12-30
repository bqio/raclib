# Справочник API

Полное описание публичных классов и методов, сгенерированное из докстрингов.

## Как устроен API

Все сущности 1С — это классы со **статическими методами**, первым аргументом
которых всегда идёт сессия:

```python
rc.Cluster.list(session)
rc.Infobase.create(session, cluster, name="TestIB", ...)
```

Методы делятся на две группы:

| Назначение | Что возвращают | Примеры |
| --- | --- | --- |
| Чтение | `dict` или `list[dict]` | `info`, `list`, `values` |
| Изменение | `None` или `str` с идентификатором | `insert`, `update`, `remove`, `create` |

Методы создания (`Cluster.insert`, `Server.insert`, `Infobase.create`,
`Rule.insert`) возвращают **строку** с идентификатором созданного объекта.

## Формат словарей

RAC печатает вывод в виде `ключ : значение`. Библиотека преобразует его так:

- дефисы в именах полей заменяются на подчёркивания:
  `expiration-timeout` → `expiration_timeout`;
- значения в кавычках теряют кавычки;
- десятичные числа приводятся к `int`, остальное остаётся строкой;
- пустая строка завершает запись. Если разделитель отсутствует, новая
  запись начинается при повторе любого ключа.

По умолчанию даже `"00123"` превращается в число `123`. Чтобы сохранить
ведущие нули в именах, передайте `preserve_quoted_numbers=True` в
`Session`, `AsyncSession` или `RawOutput`. Тогда `"00123"` станет строкой
`"00123"`, а порт без кавычек останется числом. Многострочные значения
собираются до преобразования типа.

!!! note "Типы значений зависят от версии 1С"

    Приведение к `int` срабатывает только для десятичных чисел. Если RAC вернул
    отрицательное число или число с плавающей точкой, значение останется
    строкой. Не полагайтесь на тип без проверки.

## Проверка типов записей

Функции `rc.records.is_cluster`, `is_infobase` и `is_user_session` проверяют
наличие и тип основных полей. Внутри успешной проверки анализатор типов
видит соответственно `ClusterRecord`, `InfobaseRecord` или `UserSessionRecord`.
Словарь сохраняет все дополнительные поля RAC.

```python
import raclib as rc

session = rc.Session(rc.Client("rac"), timeout=30, preserve_quoted_numbers=True)
for row in rc.Cluster.list(session):
    if rc.records.is_cluster(row):
        print(row["name"].upper(), row["port"])
```

## Разделы

- **[Кластеры и серверы](cluster.md)** — `Cluster`, `Server`, `Rule`, `Agent`.
- **[Информационные базы](infobase.md)** — `Infobase`, `BinaryDataStorage`.
- **[Сеансы и процессы](runtime.md)** — `UserSession`, `Connection`, `Process`,
  `Lock`, `Manager`, `Service`, `ServiceSetting`.
- **[Ограничения и счётчики](resources.md)** — `Counter`, `Limit`.
- **[Профили безопасности](security.md)** — `Profile` и его правила ACL.
- **[Утилиты](utils.md)** — `Client`, `Session`, `RawOutput`, `raclib.errors`.

## Асинхронная ветка

Асинхронные двойники лежат в `raclib.asynchronous` и повторяют синхронный API
с префиксом `Async`:

| Синхронный | Асинхронный |
| --- | --- |
| `raclib.Client` | `raclib.asynchronous.AsyncClient` |
| `raclib.Session` | `raclib.asynchronous.AsyncSession` |
| `raclib.Cluster` | `raclib.asynchronous.AsyncCluster` |
| `raclib.Infobase` | `raclib.asynchronous.AsyncInfobase` |
| ... | ... |

Сигнатуры методов совпадают, отличается только способ вызова: асинхронные
методы нужно `await`-ить. Подробности — в разделе
[Асинхронный режим](../guides/async.md).
