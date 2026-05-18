# Инструкция по драйверу `postgres_driver.py`

Инструкция для начинающих: вы изучаете Python и хотите работать с PostgreSQL через один понятный модуль.

**Актуальная версия:** соответствует файлу `postgres_driver.py` в этом проекте (класс `PostgresDriver`, функция `load_db_config`).

---

## 1. Что это за файл

**`postgres_driver.py`** — модуль с классом **`PostgresDriver`**.

Драйвер — это **переводчик** между Python и PostgreSQL:

- вы вызываете методы (`insert`, `select`, `create_table` и др.);
- драйвер строит SQL и отправляет его в базу;
- ответ приходит как **словарь** (`dict`): `{"id": 1, "name": "Анна"}`.

### Два уровня работы с базой

| Уровень | Что меняется | Методы драйвера |
|---------|----------------|-----------------|
| **Структура** | сама таблица (столбцы, ограничения) | `create_table`, `alter_table`, `drop_table`, `truncate_table`, `table_exists` |
| **Данные** | строки внутри таблицы | `insert`, `insert_many`, `select`, `update`, `delete`, `count`, `fetch_*`, `execute` |

Не путайте: `delete` удаляет **строки**, `drop_table` удаляет **всю таблицу**.

### CRUD по строкам

| Буква | Операция | Методы |
|-------|----------|--------|
| **C** | Create | `insert`, `insert_many` |
| **R** | Read | `select`, `select_one`, `count`, `fetch_one`, `fetch_all` |
| **U** | Update | `update` |
| **D** | Delete | `delete` |

---

## 2. Установка и настройка

### 2.1. Что нужно заранее

1. **Python 3.10+**
2. **PostgreSQL** (сервер запущен)
3. Виртуальное окружение `venv` (рекомендуется)

### 2.2. Зависимости

```powershell
.\venv\Scripts\activate
pip install -r requirements.txt
```

- `psycopg2-binary` — связь Python ↔ PostgreSQL  
- `python-dotenv` — чтение `.env`

### 2.3. Файл `.env`

Скопируйте шаблон:

```powershell
Copy-Item .env.example .env
```

Заполните `.env`:

```env
POSTGRES_HOST=localhost
POSTGRES_PORT=5432
POSTGRES_DB=test
POSTGRES_USER=User1
POSTGRES_PASSWORD=ваш_пароль
```

| Переменная | По умолчанию | Описание |
|------------|--------------|----------|
| `POSTGRES_HOST` | `localhost` | Адрес сервера |
| `POSTGRES_PORT` | `5432` | Порт |
| `POSTGRES_DB` | `postgres` | Имя базы |
| `POSTGRES_USER` | `postgres` | Пользователь |
| `POSTGRES_PASSWORD` | пусто | Пароль |

> Не публикуйте `.env` в открытых репозиториях.

### 2.4. Проверка

```powershell
python main.py
```

`main.py` — демо: создаёт таблицы, вставляет данные, выводит агрегат по заказам.

Быстрая проверка только подключения:

```python
from postgres_driver import PostgresDriver

ok, msg = PostgresDriver().test_connection()
print(ok, msg)
```

---

## 3. Подключение и транзакции

### Импорт

```python
from postgres_driver import PostgresDriver, load_db_config
```

### Создание драйвера

```python
db = PostgresDriver()
```

Параметры конструктора:

| Параметр | Описание |
|----------|----------|
| `config` | Свой словарь настроек вместо `.env` |
| `dotenv_path` | Путь к другому файлу `.env` |
| `autocommit=True` | Каждый запрос сразу сохраняется (для опытных) |

### Блок `with` (рекомендуется)

```python
with PostgresDriver() as db:
    users = db.select("users")
```

При выходе из `with`:

- нет ошибки → `commit()` (сохранить);
- была ошибка → `rollback()` (отменить);
- соединение → `close()`.

### Транзакции: что важно знать

| Метод | Делает `commit` внутри себя? |
|-------|------------------------------|
| `execute`, `fetch_one`, `fetch_all` | **Нет** — удобно для одной большой транзакции в `with` |
| `insert`, `insert_many`, `update`, `delete` | **Да** — сохраняет после вызова |
| `create_table`, `alter_table`, `drop_table`, `truncate_table` | **Да** |

Для пакетной вставки без лишних походов в БД используйте **`insert_many`** вместо цикла с `execute`.

### Свой конфиг без `.env`

```python
db = PostgresDriver(config={
    "host": "localhost",
    "port": 5432,
    "dbname": "test",
    "user": "User1",
    "password": "секрет",
    "options": "-c client_encoding=UTF8",
})
```

### Только прочитать настройки

```python
cfg = load_db_config()
print(cfg["dbname"])
```

---

## 4. Формат ответов

Строка из базы — **словарь**:

```python
{"id": 1, "name": "Анна", "age": 28}
```

Несколько строк — **список словарей**:

```python
[
    {"id": 1, "name": "Анна"},
    {"id": 2, "name": "Борис"},
]
```

Обращение к полю: `row["name"]`.

---

## 5. Работа со структурой (таблицы)

### 5.1. `create_table(ddl_sql)` — создать таблицу

Передайте полный SQL, начинающийся с `CREATE TABLE`:

```python
with PostgresDriver() as db:
    db.create_table("""
        CREATE TABLE IF NOT EXISTS users (
            id   SERIAL PRIMARY KEY,
            name TEXT NOT NULL,
            age  INT CHECK (age >= 0)
        )
    """)
```

### 5.2. `alter_table(table, alteration)` — изменить таблицу

`alteration` — **без** слов `ALTER TABLE`:

```python
db.alter_table("users", "ADD COLUMN email TEXT")
db.alter_table("users", "DROP COLUMN email")
db.alter_table("users", "RENAME COLUMN name TO full_name")
```

### 5.3. `drop_table(table, ...)` — удалить таблицу

```python
db.drop_table("users")                          # DROP TABLE IF EXISTS users
db.drop_table("users", if_exists=False)         # ошибка, если таблицы нет
db.drop_table("orders", cascade=True)           # и связанные объекты
```

### 5.4. `table_exists(table, schema="public")` — проверить наличие

```python
if db.table_exists("users"):
    print("Таблица users есть")
```

### 5.5. `truncate_table(table, ...)` — очистить строки

Таблица остаётся, удаляются все строки:

```python
db.truncate_table("orders")
db.truncate_table("users", restart_identity=True, cascade=True)
```

`restart_identity=True` — сбросить счётчик `SERIAL` (id снова с 1).

---

## 6. CRUD по строкам (данные)

### 6.1. `insert(table, data, returning=True)` — одна строка

```python
user = db.insert("users", {"name": "Анна", "age": 28})
print(user["id"])
```

`returning=False` — вернёт только число затронутых строк.

### 6.2. `insert_many(table, rows)` — много строк (быстро)

```python
db.insert_many("orders", [
    {"user_id": 1, "amount": 1250.00},
    {"user_id": 1, "amount": 340.50},
    {"user_id": 2, "amount": 890.00},
])
```

Все словари должны иметь **одинаковые ключи**. Один вызов = один `executemany` (эффективнее цикла).

### 6.3. `select(table, ...)` — несколько строк

```python
all_users = db.select("users")

filtered = db.select(
    "users",
    columns=["name", "age"],
    where="age >= %s",
    params=(18,),
    order_by="name",
    limit=10,
    offset=0,
)
```

| Параметр | Описание |
|----------|----------|
| `columns` | Список столбцов или `None` (= все) |
| `where` | Условие **без** `WHERE`, с `%s` |
| `params` | Значения для `%s` |
| `order_by` | Например `"id DESC"` |
| `limit`, `offset` | Пагинация |

### 6.4. `select_one(table, ...)` — одна строка

```python
user = db.select_one("users", where="id = %s", params=(1,))
```

Если не найдено → `None`.

### 6.5. `count(table, where=None, params=None)`

```python
total = db.count("users")
adults = db.count("users", where="age >= %s", params=(18,))
```

### 6.6. `update(table, data, where, where_params, returning=False)`

```python
n = db.update(
    "users",
    {"age": 29},
    "id = %s",
    (1,),
)
```

`where` обязателен (нельзя обновить всю таблицу случайно).

С возвратом строк: `returning=True`.

### 6.7. `delete(table, where, where_params, returning=False)`

```python
n = db.delete("users", "id = %s", (1,))
```

`where` обязателен.

---

## 7. Произвольный SQL

### `execute(query, params)` — без возврата строк

```python
db.execute("DELETE FROM logs WHERE created_at < %s", ("2020-01-01",))
```

Подходит для DDL и команд без `RETURNING`. **Не делает** `commit` сам по себе (кроме выхода из `with`).

### `fetch_one` / `fetch_all` — с возвратом строк

```python
row = db.fetch_one("SELECT version() AS version")
stats = db.fetch_all(
    """
    SELECT u.name, COALESCE(SUM(o.amount), 0) AS total
    FROM users u
    LEFT JOIN orders o ON o.user_id = u.id
    GROUP BY u.id, u.name
    ORDER BY total DESC
    """
)
```

Пакетная вставка с получением id:

```python
rows = db.fetch_all(
    """
    INSERT INTO users (name, age) VALUES
        (%s, %s), (%s, %s), (%s, %s)
    RETURNING id
    """,
    ("Анна", 28, "Борис", 35, "Вера", 22),
)
ids = [r["id"] for r in rows]
```

---

## 8. Служебные методы

| Метод | Назначение |
|-------|------------|
| `connect()` | Открыть соединение |
| `close()` | Закрыть соединение |
| `commit()` | Сохранить изменения вручную |
| `rollback()` | Отменить изменения |
| `config` | Копия параметров подключения |
| `test_connection()` | `(True, "версия...")` или `(False, "ошибка")` |

---

## 9. Полный пример для новичка

```python
from decimal import Decimal

from postgres_driver import PostgresDriver

SQL_ORDERS = """
CREATE TABLE IF NOT EXISTS orders (
    id      SERIAL PRIMARY KEY,
    user_id INT NOT NULL REFERENCES users(id),
    amount  NUMERIC(10,2) NOT NULL
)
"""

def main():
    with PostgresDriver() as db:
        # Структура
        db.create_table("""
            CREATE TABLE IF NOT EXISTS users (
                id SERIAL PRIMARY KEY,
                name TEXT NOT NULL
            )
        """)
        db.create_table(SQL_ORDERS)

        if not db.table_exists("users"):
            print("Таблица users не создана")
            return

        # Данные
        user = db.insert("users", {"name": "Анна"})
        db.insert_many("orders", [
            {"user_id": user["id"], "amount": Decimal("100.00")},
            {"user_id": user["id"], "amount": Decimal("250.50")},
        ])

        # Чтение
        rows = db.fetch_all(
            "SELECT name, SUM(amount) AS total FROM users u "
            "JOIN orders o ON o.user_id = u.id GROUP BY u.name"
        )
        for r in rows:
            print(f"{r['name']} — {r['total']:.2f}")

        # Обновление и удаление
        db.update("users", {"name": "Анна И."}, "id = %s", (user["id"],))
        db.delete("orders", "user_id = %s", (user["id"],))
        db.delete("users", "id = %s", (user["id"],))

if __name__ == "__main__":
    main()
```

---

## 10. Использование в другом проекте

1. Скопируйте `postgres_driver.py` и `.env` (или задайте переменные окружения).
2. Установите: `pip install psycopg2-binary python-dotenv`
3. Импортируйте: `from postgres_driver import PostgresDriver`

```python
db = PostgresDriver(dotenv_path=r"D:\проект\config\.env")
```

---

## 11. Правила имён и безопасность

### Имена таблиц и столбцов

Допустимо: `users`, `user_id`, `order_items`  
Нельзя: `users-table`, `select`, кириллица

### Плейсхолдеры `%s`

```python
# ПЛОХО — опасно
db.select("users", where=f"name = '{name}'")

# ХОРОШО
db.select("users", where="name = %s", params=(name,))
```

В `where` и `order_by` не подставляйте пользовательский ввод напрямую — только через `%s` и `params`.

---

## 12. Частые ошибки

| Ошибка | Что делать |
|--------|------------|
| `fe_sendauth: no password supplied` | Заполните `POSTGRES_PASSWORD` в `.env` |
| `нет доступа к схеме public` | Выдайте права: `GRANT ALL ON SCHEMA public TO "User1";` |
| `The term .\venv\...` | В PowerShell: `.\venv\Scripts\python`, не `\.\venv\...` |
| `UnicodeDecodeError` | В конфиге есть `options: "-c client_encoding=UTF8"` |
| `where обязателен` | В `update`/`delete` укажите условие `"id = %s"` |
| `Недопустимое имя таблицы` | Только латиница, цифры, `_` |
| Таблица не существует | Сначала `create_table` или проверьте `table_exists` |

---

## 13. Шпаргалка всех методов

```python
from postgres_driver import PostgresDriver, load_db_config

with PostgresDriver() as db:
    # Подключение / транзакции
    db.connect()
    db.close()
    db.commit()
    db.rollback()
    ok, msg = db.test_connection()

    # Структура (таблицы)
    db.create_table("CREATE TABLE IF NOT EXISTS t (id SERIAL PRIMARY KEY)")
    db.alter_table("t", "ADD COLUMN x TEXT")
    db.drop_table("t")
    db.table_exists("t")
    db.truncate_table("t", restart_identity=True)

    # Данные (строки)
    db.insert("t", {"x": "a"})
    db.insert_many("t", [{"x": "b"}, {"x": "c"}])
    db.select("t", where="x = %s", params=("a",))
    db.select_one("t", where="id = %s", params=(1,))
    db.count("t")
    db.update("t", {"x": "new"}, "id = %s", (1,))
    db.delete("t", "id = %s", (1,))

    # Свой SQL
    db.execute("SQL без SELECT")
    db.fetch_one("SELECT 1 AS n")
    db.fetch_all("SELECT * FROM t")
```

---

## 14. Справочник: что экспортирует модуль

```python
from postgres_driver import PostgresDriver, load_db_config
```

Внутренние функции (`_default_dotenv_path`, `_validate_identifier` и т.п.) — для самого драйвера, в обычном коде их не вызывают.

---

## 15. Глоссарий

| Термин | Простыми словами |
|--------|------------------|
| **Модуль** | Файл `.py` для импорта |
| **Класс** | `PostgresDriver` — «чертёж» драйвера |
| **Метод** | Функция у объекта: `db.select(...)` |
| **DDL** | Язык изменения структуры (`CREATE`, `ALTER`, `DROP`) |
| **DML** | Работа со строками (`INSERT`, `SELECT`, `UPDATE`, `DELETE`) |
| **Транзакция** | Группа операций: всё сохранить или всё отменить |
| **commit** | Сохранить |
| **rollback** | Отменить |
| **SERIAL** | Автонумерация id |
| **LEFT JOIN** | Выборка с учётом строк без пары (как в `main.py`) |

---

## 16. Связь с файлами проекта

| Файл | Роль |
|------|------|
| `postgres_driver.py` | Драйвер (этот документ о нём) |
| `main.py` | Демо: таблицы, вставка, агрегат, вывод в консоль |
| `.env` | Ваши секреты (не в git) |
| `.env.example` | Шаблон без пароля |
| `requirements.txt` | Зависимости |

Удачи в обучении.
