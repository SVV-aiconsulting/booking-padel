"""
Универсальный драйвер PostgreSQL (один файл — копируйте в любой проект).

Подключение: psycopg2, настройки из .env (POSTGRES_*).

Создание таблицы из класса-модели (create_table_from_model / generate_create_table_sql):
  TABLE_NAME — имя таблицы (обязательно);
  PK_COLUMN — столбец первичного ключа (по умолчанию "id");
  PK_INIT_PARAM — параметр __init__, который в БД соответствует PK_COLUMN, не дублируется в DDL;
  FOREIGN_KEYS — словарь {столбец: (таблица, столбец), ...} для REFERENCES.
"""

from __future__ import annotations

import inspect
import os
import re
import types
from datetime import date, datetime
from pathlib import Path
from typing import Any, Mapping, Sequence, Union, get_args, get_origin

import psycopg2
from dotenv import load_dotenv
from psycopg2 import sql
from psycopg2.extras import RealDictCursor

# Регулярное выражение: допустимые имена таблиц и столбцов (латиница, цифры, _)
_IDENTIFIER_RE = re.compile(r"^[a-zA-Z_][a-zA-Z0-9_]*$")

__all__ = [
    "PostgresDriver",
    "load_db_config",
    "python_type_to_postgres",
    "generate_create_table_sql",
]


def _default_dotenv_path() -> Path:
    # Внутренняя функция: путь к файлу .env рядом с postgres_driver.py
    return Path(__file__).resolve().parent / ".env"


def load_db_config(
    *,
    dotenv_path: str | Path | None = None,
    overrides: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    # Читает настройки подключения из .env и переменных окружения.
    # Возвращает словарь: host, port, dbname, user, password.
    if dotenv_path is not None:
        load_dotenv(dotenv_path)
    else:
        load_dotenv(_default_dotenv_path())
        load_dotenv()

    config = {
        "host": os.getenv("POSTGRES_HOST", "localhost"),
        "port": int(os.getenv("POSTGRES_PORT", "5432")),
        "dbname": os.getenv("POSTGRES_DB", "postgres"),
        "user": os.getenv("POSTGRES_USER", "postgres"),
        "password": os.getenv("POSTGRES_PASSWORD", ""),
        "options": "-c client_encoding=UTF8",
    }
    if overrides:
        config.update(overrides)
    return config


def python_type_to_postgres(python_type: Any) -> str:
    # Сопоставляет тип Python с типом столбца PostgreSQL.
    # Пример: str → VARCHAR(255), int → INTEGER, date → DATE.
    resolved = _unwrap_annotation(python_type)

    if resolved is str:
        return "VARCHAR(255)"
    if resolved is int:
        return "INTEGER"
    if resolved is bool:
        return "BOOLEAN"
    if resolved is float:
        return "DOUBLE PRECISION"
    if resolved is date:
        return "DATE"
    if resolved is datetime:
        return "TIMESTAMP"

    raise TypeError(
        f"Неизвестный тип для столбца таблицы: {python_type!r}. "
        "Добавьте сопоставление в python_type_to_postgres."
    )


def generate_create_table_sql(model_class: type) -> str:
    # Генерирует SQL CREATE TABLE IF NOT EXISTS по классу-модели.
    # Обязательно на классе: TABLE_NAME.
    # Опционально: PK_COLUMN, PK_INIT_PARAM, FOREIGN_KEYS (см. create_table_from_model).
    if not hasattr(model_class, "TABLE_NAME"):
        raise ValueError(f"У класса {model_class.__name__!r} нет константы TABLE_NAME")

    table_name = model_class.TABLE_NAME
    pk_column = getattr(model_class, "PK_COLUMN", "id")
    pk_init_param = getattr(model_class, "PK_INIT_PARAM", None)
    foreign_keys: Mapping[str, tuple[str, str]] = getattr(model_class, "FOREIGN_KEYS", {}) or {}

    PostgresDriver._validate_identifier(table_name)
    PostgresDriver._validate_identifier(pk_column)

    column_defs: list[str] = [f"{pk_column} SERIAL PRIMARY KEY"]

    signature = inspect.signature(model_class.__init__)
    for param_name, param in signature.parameters.items():
        if param_name == "self":
            continue

        if _skip_init_param(param_name, pk_column=pk_column, pk_init_param=pk_init_param):
            continue

        PostgresDriver._validate_identifier(param_name)
        pg_type = python_type_to_postgres(param.annotation)
        parts = [param_name, pg_type]

        if not _allows_null(param):
            parts.append("NOT NULL")

        fk_sql = _foreign_key_sql(param_name, foreign_keys)
        if fk_sql:
            parts.append(fk_sql.strip())

        default_sql = _default_sql(param)
        if default_sql:
            parts.append(default_sql)

        column_defs.append(" ".join(parts))

    columns_sql = ",\n    ".join(column_defs)
    return f"CREATE TABLE IF NOT EXISTS {table_name} (\n    {columns_sql}\n)"


def _unwrap_annotation(annotation: Any) -> Any:
    # Убирает Optional / int | None, оставляя основной тип.
    if annotation is inspect.Parameter.empty:
        return str

    origin = get_origin(annotation)
    if origin is Union or origin is types.UnionType:
        non_none = [arg for arg in get_args(annotation) if arg is not type(None)]
        if len(non_none) == 1:
            return non_none[0]

    return annotation


def _is_optional(annotation: Any) -> bool:
    if annotation is inspect.Parameter.empty:
        return False
    origin = get_origin(annotation)
    if origin is Union or origin is types.UnionType:
        return type(None) in get_args(annotation)
    return False


def _skip_init_param(
    param_name: str,
    *,
    pk_column: str,
    pk_init_param: str | None,
) -> bool:
    # Параметр конструктора уже отражён в SERIAL PRIMARY KEY — не дублируем столбец.
    if pk_init_param is not None and param_name == pk_init_param:
        return True
    if pk_init_param is None and param_name == pk_column:
        return True
    return False


def _foreign_key_sql(
    column_name: str,
    foreign_keys: Mapping[str, tuple[str, str]],
) -> str:
    ref = foreign_keys.get(column_name)
    if ref is None:
        return ""
    ref_table, ref_column = ref
    PostgresDriver._validate_identifier(ref_table)
    PostgresDriver._validate_identifier(ref_column)
    return f" REFERENCES {ref_table}({ref_column})"


def _allows_null(param: inspect.Parameter) -> bool:
    if _is_optional(param.annotation):
        return True
    if param.default is not inspect.Parameter.empty and param.default is None:
        return True
    return False


def _default_sql(param: inspect.Parameter) -> str:
    if param.default is inspect.Parameter.empty:
        return ""
    value = param.default
    if value is None:
        return ""
    if isinstance(value, bool):
        return f"DEFAULT {'TRUE' if value else 'FALSE'}"
    if isinstance(value, str):
        escaped = value.replace("'", "''")
        return f"DEFAULT '{escaped}'"
    if isinstance(value, (int, float)):
        return f"DEFAULT {value}"
    return ""


class PostgresDriver:
    # Главный класс-драйвер: подключение к PostgreSQL и работа с данными и таблицами.

    def __init__(
        self,
        config: Mapping[str, Any] | None = None,
        *,
        dotenv_path: str | Path | None = None,
        autocommit: bool = False,
    ) -> None:
        # Конструктор: создаёт объект драйвера (ещё без подключения к БД).
        # config — свой словарь настроек; иначе читается из .env.
        # autocommit=True — каждый запрос сразу сохраняется без commit().
        self._config = dict(config) if config is not None else load_db_config(dotenv_path=dotenv_path)
        self._autocommit = autocommit
        self._conn: psycopg2.extensions.connection | None = None

    @property
    def config(self) -> dict[str, Any]:
        # Свойство: копия текущих параметров подключения (host, port, dbname и т.д.).
        return self._config.copy()

    @staticmethod
    def _validate_identifier(name: str) -> None:
        # Проверяет, что имя таблицы/столбца безопасное (защита от ошибок в SQL).
        if not _IDENTIFIER_RE.match(name):
            raise ValueError(f"Недопустимое имя таблицы или столбца: {name!r}")

    def connect(self) -> PostgresDriver:
        # Открывает соединение с PostgreSQL. Можно вызывать повторно после close().
        if self._conn is None or self._conn.closed:
            self._conn = psycopg2.connect(**self._config)
            self._conn.autocommit = self._autocommit
        return self

    def close(self) -> None:
        # Закрывает соединение с базой. Всегда вызывайте в конце работы.
        if self._conn is not None and not self._conn.closed:
            self._conn.close()
        self._conn = None

    def __enter__(self) -> PostgresDriver:
        # Вход в блок with: автоматически подключается к БД.
        return self.connect()

    def __exit__(self, exc_type, exc, tb) -> None:
        # Выход из with: при успехе — commit(), при ошибке — rollback(), затем close().
        if self._conn is not None and not self._autocommit:
            if exc_type is None:
                self._conn.commit()
            else:
                self._conn.rollback()
        self.close()

    def _ensure_connected(self) -> psycopg2.extensions.connection:
        # Служебная: гарантирует, что соединение открыто, иначе подключается.
        if self._conn is None or self._conn.closed:
            self.connect()
        assert self._conn is not None
        return self._conn

    def _cursor(self):
        # Служебная: создаёт курсор; строки приходят как словари (имя_столбца → значение).
        return self._ensure_connected().cursor(cursor_factory=RealDictCursor)

    def _commit_if_needed(self) -> None:
        # Служебная: сохраняет изменения, если не включён autocommit.
        if not self._autocommit:
            self._ensure_connected().commit()

    def commit(self) -> None:
        # Вручную сохраняет (фиксирует) все изменения в текущей транзакции.
        self._ensure_connected().commit()

    def rollback(self) -> None:
        # Отменяет все изменения в текущей транзакции с момента последнего commit.
        self._ensure_connected().rollback()

    # --- Работа со структурой базы (таблицы): CREATE / ALTER / DROP ---

    def create_table(self, ddl_sql: str) -> None:
        # Создаёт таблицу по готовому SQL-запросу CREATE TABLE ...
        # Пример: db.create_table("CREATE TABLE IF NOT EXISTS users (id SERIAL PRIMARY KEY)")
        query = ddl_sql.strip()
        if not query.upper().startswith("CREATE TABLE"):
            raise ValueError("Ожидается SQL-запрос, начинающийся с CREATE TABLE")
        self.execute(query)
        self._commit_if_needed()

    def alter_table(self, table: str, alteration: str) -> None:
        # Изменяет структуру существующей таблицы (ALTER TABLE).
        # table — имя таблицы; alteration — что сделать, БЕЗ слов ALTER TABLE.
        # Пример: db.alter_table("users", "ADD COLUMN email TEXT")
        self._validate_identifier(table)
        action = alteration.strip()
        if not action:
            raise ValueError("alteration не может быть пустым")
        query = sql.SQL("ALTER TABLE {} ").format(sql.Identifier(table)) + sql.SQL(action)
        with self._cursor() as cur:
            cur.execute(query)
        self._commit_if_needed()

    def drop_table(
        self,
        table: str,
        *,
        if_exists: bool = True,
        cascade: bool = False,
    ) -> None:
        # Удаляет таблицу из базы (DROP TABLE).
        # if_exists=True — не будет ошибки, если таблицы уже нет.
        # cascade=True — удалит и связанные объекты (например, внешние ключи).
        self._validate_identifier(table)
        parts: list[sql.SQL] = [sql.SQL("DROP TABLE")]
        if if_exists:
            parts.append(sql.SQL("IF EXISTS"))
        parts.append(sql.Identifier(table))
        query = sql.SQL(" ").join(parts)
        if cascade:
            query += sql.SQL(" CASCADE")
        with self._cursor() as cur:
            cur.execute(query)
        self._commit_if_needed()

    def table_exists(self, table: str, schema: str = "public") -> bool:
        # Проверяет, существует ли таблица в базе. Возвращает True или False.
        self._validate_identifier(table)
        self._validate_identifier(schema)
        row = self.fetch_one(
            """
            SELECT EXISTS (
                SELECT 1
                FROM information_schema.tables
                WHERE table_schema = %s AND table_name = %s
            ) AS exists_flag
            """,
            (schema, table),
        )
        return bool(row and row["exists_flag"])

    def create_table_from_model(
        self,
        model_class: type,
        *,
        schema: str = "public",
    ) -> bool:
        # Создаёт таблицу по классу-модели, если её ещё нет.
        # На классе: TABLE_NAME (обязательно); PK_COLUMN, PK_INIT_PARAM, FOREIGN_KEYS (по желанию).
        # Возвращает True — таблица создана; False — уже существовала, SQL не выполнялся.
        if not hasattr(model_class, "TABLE_NAME"):
            raise ValueError(f"У класса {model_class.__name__!r} нет константы TABLE_NAME")

        table_name = model_class.TABLE_NAME
        self._validate_identifier(table_name)
        self._validate_identifier(schema)

        if self.table_exists(table_name, schema=schema):
            return False

        ddl = generate_create_table_sql(model_class)
        self.create_table(ddl)
        return True

    def truncate_table(
        self,
        table: str,
        *,
        cascade: bool = False,
        restart_identity: bool = False,
    ) -> None:
        # Очищает таблицу (удаляет все строки, таблица остаётся).
        # restart_identity=True — сбросит счётчик SERIAL/id.
        self._validate_identifier(table)
        query = sql.SQL("TRUNCATE TABLE {}").format(sql.Identifier(table))
        options: list[str] = []
        if restart_identity:
            options.append("RESTART IDENTITY")
        if cascade:
            options.append("CASCADE")
        if options:
            query += sql.SQL(" ") + sql.SQL(" ".join(options))
        with self._cursor() as cur:
            cur.execute(query)
        self._commit_if_needed()

    # --- Произвольный SQL и CRUD по строкам ---

    def execute(
        self,
        query: str,
        params: Sequence[Any] | Mapping[str, Any] | None = None,
    ) -> int:
        # Выполняет SQL без возврата строк (CREATE, DELETE, UPDATE без RETURNING).
        # Возвращает число затронутых строк (rowcount).
        with self._cursor() as cur:
            cur.execute(query, params)
            return cur.rowcount

    def fetch_one(
        self,
        query: str,
        params: Sequence[Any] | Mapping[str, Any] | None = None,
    ) -> dict[str, Any] | None:
        # Выполняет SELECT (или INSERT ... RETURNING) и возвращает одну строку-словарь.
        # Если строк нет — возвращает None.
        with self._cursor() as cur:
            cur.execute(query, params)
            row = cur.fetchone()
        return dict(row) if row else None

    def fetch_all(
        self,
        query: str,
        params: Sequence[Any] | Mapping[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        # Выполняет SELECT и возвращает список строк (каждая строка — словарь).
        with self._cursor() as cur:
            cur.execute(query, params)
            rows = cur.fetchall()
        return [dict(row) for row in rows]

    def insert(
        self,
        table: str,
        data: Mapping[str, Any],
        *,
        returning: bool = True,
    ) -> dict[str, Any] | int:
        # CREATE: вставляет одну строку в таблицу.
        # data — словарь {имя_столбца: значение}.
        # returning=True — вернёт вставленную строку; False — только число строк.
        if not data:
            raise ValueError("data не может быть пустым")

        self._validate_identifier(table)
        columns = list(data.keys())
        for col in columns:
            self._validate_identifier(col)

        values = [data[col] for col in columns]
        base = sql.SQL("INSERT INTO {} ({}) VALUES ({})").format(
            sql.Identifier(table),
            sql.SQL(", ").join(sql.Identifier(c) for c in columns),
            sql.SQL(", ").join(sql.Placeholder() * len(columns)),
        )

        with self._cursor() as cur:
            if returning:
                query = base + sql.SQL(" RETURNING *")
                cur.execute(query, values)
                row = cur.fetchone()
                self._commit_if_needed()
                return dict(row) if row else {}

            cur.execute(base, values)
            self._commit_if_needed()
            return cur.rowcount

    def insert_many(
        self,
        table: str,
        rows: Sequence[Mapping[str, Any]],
    ) -> int:
        # CREATE: вставляет много строк за один вызов (executemany — быстрее цикла).
        # Все словари в rows должны иметь одинаковые ключи (столбцы).
        if not rows:
            return 0

        self._validate_identifier(table)
        columns = list(rows[0].keys())
        for col in columns:
            self._validate_identifier(col)

        for row in rows:
            if list(row.keys()) != columns:
                raise ValueError("Все строки должны иметь одинаковый набор столбцов")

        query = sql.SQL("INSERT INTO {} ({}) VALUES ({})").format(
            sql.Identifier(table),
            sql.SQL(", ").join(sql.Identifier(c) for c in columns),
            sql.SQL(", ").join(sql.Placeholder() * len(columns)),
        )
        params = [[row[col] for col in columns] for row in rows]

        with self._cursor() as cur:
            cur.executemany(query, params)
            count = cur.rowcount
        self._commit_if_needed()
        return count

    def select(
        self,
        table: str,
        *,
        columns: Sequence[str] | None = None,
        where: str | None = None,
        params: Sequence[Any] | None = None,
        order_by: str | None = None,
        limit: int | None = None,
        offset: int | None = None,
    ) -> list[dict[str, Any]]:
        # READ: читает несколько строк из таблицы.
        # where — условие без слова WHERE, с плейсхолдерами %s; params — значения для них.
        self._validate_identifier(table)
        cols = columns or ["*"]
        if cols != ["*"]:
            for col in cols:
                self._validate_identifier(col)
            col_sql = sql.SQL(", ").join(sql.Identifier(c) for c in cols)
        else:
            col_sql = sql.SQL("*")

        query = sql.SQL("SELECT {} FROM {}").format(col_sql, sql.Identifier(table))
        args: list[Any] = list(params or [])

        if where:
            query += sql.SQL(" WHERE ") + sql.SQL(where)
        if order_by:
            query += sql.SQL(" ORDER BY ") + sql.SQL(order_by)
        if limit is not None:
            query += sql.SQL(" LIMIT %s")
            args.append(limit)
        if offset is not None:
            query += sql.SQL(" OFFSET %s")
            args.append(offset)

        with self._cursor() as cur:
            cur.execute(query, args)
            rows = cur.fetchall()
        return [dict(row) for row in rows]

    def select_one(
        self,
        table: str,
        *,
        columns: Sequence[str] | None = None,
        where: str | None = None,
        params: Sequence[Any] | None = None,
        order_by: str | None = None,
    ) -> dict[str, Any] | None:
        # READ: читает одну строку (или None, если не найдено).
        rows = self.select(
            table,
            columns=columns,
            where=where,
            params=params,
            order_by=order_by,
            limit=1,
        )
        return rows[0] if rows else None

    def update(
        self,
        table: str,
        data: Mapping[str, Any],
        where: str,
        where_params: Sequence[Any] | None = None,
        *,
        returning: bool = False,
    ) -> list[dict[str, Any]] | int:
        # UPDATE: обновляет строки в таблице по условию where (без слова WHERE).
        # data — какие столбцы менять; where_params — значения для %s в where.
        if not data:
            raise ValueError("data не может быть пустым")
        if not where.strip():
            raise ValueError("where обязателен для безопасного UPDATE")

        self._validate_identifier(table)
        columns = list(data.keys())
        for col in columns:
            self._validate_identifier(col)

        set_clause = sql.SQL(", ").join(
            sql.SQL("{} = {}").format(sql.Identifier(col), sql.Placeholder())
            for col in columns
        )
        query = sql.SQL("UPDATE {} SET {} WHERE ").format(
            sql.Identifier(table),
            set_clause,
        ) + sql.SQL(where)

        args = [data[col] for col in columns] + list(where_params or [])

        with self._cursor() as cur:
            if returning:
                query = query + sql.SQL(" RETURNING *")
            cur.execute(query, args)
            if returning:
                rows = [dict(r) for r in cur.fetchall()]
            else:
                rows = cur.rowcount
        self._commit_if_needed()
        return rows

    def delete(
        self,
        table: str,
        where: str,
        where_params: Sequence[Any] | None = None,
        *,
        returning: bool = False,
    ) -> list[dict[str, Any]] | int:
        # DELETE: удаляет строки по условию where (без слова WHERE).
        if not where.strip():
            raise ValueError("where обязателен для безопасного DELETE")

        self._validate_identifier(table)
        query = sql.SQL("DELETE FROM {} WHERE ").format(sql.Identifier(table)) + sql.SQL(where)

        with self._cursor() as cur:
            if returning:
                query = query + sql.SQL(" RETURNING *")
            cur.execute(query, list(where_params or []))
            if returning:
                result: list[dict[str, Any]] | int = [dict(r) for r in cur.fetchall()]
            else:
                result = cur.rowcount
        self._commit_if_needed()
        return result

    def count(
        self,
        table: str,
        where: str | None = None,
        params: Sequence[Any] | None = None,
    ) -> int:
        # READ: возвращает количество строк в таблице (опционально с фильтром where).
        self._validate_identifier(table)
        query = sql.SQL("SELECT COUNT(*) AS cnt FROM {}").format(sql.Identifier(table))
        args: list[Any] = list(params or [])
        if where:
            query += sql.SQL(" WHERE ") + sql.SQL(where)

        with self._cursor() as cur:
            cur.execute(query, args)
            row = cur.fetchone()
        return int(row["cnt"]) if row else 0

    def test_connection(self) -> tuple[bool, str]:
        # Проверяет, удаётся ли подключиться к базе.
        # Возвращает кортеж: (True, "версия PostgreSQL") или (False, "текст ошибки").
        try:
            with self:
                row = self.fetch_one("SELECT version() AS version")
            if row:
                return True, row["version"]
            return False, "Не удалось получить версию сервера"
        except psycopg2.Error as e:
            return False, str(e)
