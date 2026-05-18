# backend.py — логика мини-приложения бронирования падел-кортов.
# Здесь собираются действия: создать клиента, забронировать корт, изменить, удалить.
# Модели (User, Court, Booking) описывают данные; postgres_driver — работа с PostgreSQL.

# date — тип для календарной даты бронирования (год-месяц-день)
from datetime import date

from postgres_driver import PostgresDriver

DISPLAY_DATE_FMT = "%d.%m.%Y"


def _fmt_date(value: date) -> str:
    return value.strftime(DISPLAY_DATE_FMT)
# Классы-модели из папки models
from models.users import User
from models.courts import Court
from models.booking import Booking

# Порядок создания таблиц: сначала users и courts, потом bookings (у неё внешние ключи)
_MODELS_IN_ORDER = (User, Court, Booking)


# --- Подготовка базы данных ---


def _upgrade_bookings_schema(db: PostgresDriver) -> None:
    # Добавляет столбец duration_hours в существующую таблицу bookings (для старых баз).
    row = db.fetch_one(
        """
        SELECT 1 AS found
        FROM information_schema.columns
        WHERE table_schema = 'public'
          AND table_name = 'bookings'
          AND column_name = 'duration_hours'
        """
    )
    if not row:
        db.alter_table(Booking.TABLE_NAME, "ADD COLUMN duration_hours INTEGER NOT NULL DEFAULT 1")


def ensure_tables() -> None:
    # Проверяет таблицы users, courts, bookings; если нет — создаёт через драйвер.
    # with PostgresDriver() — открывает соединение и в конце закрывает его автоматически.
    with PostgresDriver() as db:
        for model in _MODELS_IN_ORDER:
            # create_table_from_model читает TABLE_NAME и поля из класса-модели
            created = db.create_table_from_model(model)
            status = "создана" if created else "уже есть"
            print(f"  {model.TABLE_NAME}: {status}")
        _upgrade_bookings_schema(db)


def seed_courts_if_empty(count: int = 10) -> int:
    # Для учебного примера: если кортов в БД нет — создаёт count кортов (по умолчанию 10).
    # Возвращает, сколько кортов добавили (0 — если корты уже были).
    with PostgresDriver() as db:
        # count — сколько строк сейчас в таблице courts
        if db.count(Court.TABLE_NAME) > 0:
            return 0

        # range(1, count + 1) даёт числа 1, 2, … 10 — номера кортов
        for number in range(1, count + 1):
            court = Court(
                name=f"Корт {number}",
                description="Учебный корт клуба",
                is_active=True,
            )
            _save_court(db, court)

        return count


# --- Вспомогательные функции: модель ↔ словарь для драйвера ---
# Драйвер insert/update принимает dict; модели — объекты Python. Эти функции переводят форматы.


def _user_to_dict(user: User) -> dict:
    # Объект User → словарь для insert/update в таблицу users (без id — его даёт база).
    return {
        "first_name": user.first_name,
        "last_name": user.last_name,
        "email": user.email,
        "phone": user.phone,
    }


def _row_to_user(row: dict) -> User:
    # Строка из БД (словарь от select) → объект User для работы в коде.
    return User(
        first_name=row["first_name"],
        last_name=row["last_name"],
        email=row["email"],
        phone=row.get("phone") or "",
        user_id=row["id"],  # в таблице столбец id, в модели — user_id
    )


def _court_to_dict(court: Court) -> dict:
    # Объект Court → словарь для insert/update в таблицу courts.
    return {
        "name": court.name,
        "description": court.description,
        "is_active": court.is_active,
    }


def _row_to_court(row: dict) -> Court:
    # Строка из БД → объект Court.
    return Court(
        name=row["name"],
        description=row.get("description") or "",
        is_active=bool(row["is_active"]),
        court_id=row["id"],
    )


def _booking_to_dict(booking: Booking) -> dict:
    # Объект Booking → словарь для insert/update в таблицу bookings.
    return {
        "user_id": booking.user_id,
        "court_id": booking.court_id,
        "booking_date": booking.booking_date,
        "start_hour": booking.start_hour,
        "duration_hours": booking.duration_hours,
    }


def _row_to_booking(row: dict) -> Booking:
    # Строка из БД → объект Booking.
    return Booking(
        user_id=row["user_id"],
        court_id=row["court_id"],
        booking_date=row["booking_date"],
        start_hour=row["start_hour"],
        duration_hours=int(row.get("duration_hours") or 1),
        booking_id=row["id"],
    )


def _save_court(db: PostgresDriver, court: Court) -> Court:
    # Внутренняя функция: сохраняет корт через переданное соединение db (без нового with).
    row = db.insert(Court.TABLE_NAME, _court_to_dict(court))
    court.id = row["id"]  # база вернула новую строку с полем id
    return court


# --- Клиенты (users): CREATE, READ, UPDATE, DELETE ---


def create_client(
    first_name: str,
    last_name: str,
    email: str,
    phone: str = "",
) -> User:
    # CREATE: создаёт нового клиента в таблице users и возвращает объект User с id.
    ensure_tables()  # на всякий случай проверим, что таблица существует

    user = User(first_name=first_name, last_name=last_name, email=email, phone=phone)

    with PostgresDriver() as db:
        row = db.insert(User.TABLE_NAME, _user_to_dict(user))
        user.id = row["id"]  # записываем id из базы в объект

    return user


def get_client(user_id: int) -> User | None:
    # READ: один клиент по id; None — если такого id нет.
    with PostgresDriver() as db:
        # %s — плейсхолдер: значение подставится безопасно из params
        row = db.select_one(User.TABLE_NAME, where="id = %s", params=(user_id,))
    # если row есть — превращаем в User, иначе None
    return _row_to_user(row) if row else None


def list_clients() -> list[User]:
    # READ: все клиенты из таблицы, отсортированные по id.
    with PostgresDriver() as db:
        rows = db.select(User.TABLE_NAME, order_by="id")
    # list comprehension: для каждой строки создаём объект User
    return [_row_to_user(row) for row in rows]


def update_client(user: User) -> User:
    # UPDATE: обновляет поля клиента в БД (у user обязательно должен быть id).
    if user.id is None:
        raise ValueError("Нельзя обновить клиента без id")

    with PostgresDriver() as db:
        db.update(
            User.TABLE_NAME,
            _user_to_dict(user),       # какие столбцы менять
            where="id = %s",           # условие: только эта строка
            where_params=(user.id,),   # значение для %s в where
        )

    return user


def delete_client(user_id: int) -> bool:
    # DELETE: удаляет клиента по id. True — удалили, False — такого id не было.
    with PostgresDriver() as db:
        # Сначала проверяем, нет ли у клиента бронирований (связь по внешнему ключу)
        bookings_count = db.count(Booking.TABLE_NAME, where="user_id = %s", params=(user_id,))
        if bookings_count > 0:
            raise ValueError(
                f"У клиента id={user_id} есть бронирования ({bookings_count}). "
                "Сначала удалите брони."
            )

        deleted = db.delete(User.TABLE_NAME, where="id = %s", where_params=(user_id,))
        return deleted > 0  # delete вернул число удалённых строк


# --- Корты (courts): CREATE, READ, UPDATE, DELETE ---


def create_court(name: str, description: str = "", is_active: bool = True) -> Court:
    # CREATE: добавляет корт в таблицу courts.
    ensure_tables()

    court = Court(name=name, description=description, is_active=is_active)

    with PostgresDriver() as db:
        return _save_court(db, court)


def get_court(court_id: int) -> Court | None:
    # READ: один корт по id или None.
    with PostgresDriver() as db:
        row = db.select_one(Court.TABLE_NAME, where="id = %s", params=(court_id,))
    return _row_to_court(row) if row else None


def list_courts(only_active: bool = False) -> list[Court]:
    # READ: список кортов. only_active=True — только те, что можно бронировать.
    with PostgresDriver() as db:
        if only_active:
            rows = db.select(Court.TABLE_NAME, where="is_active = %s", params=(True,), order_by="id")
        else:
            rows = db.select(Court.TABLE_NAME, order_by="id")
    return [_row_to_court(row) for row in rows]


def update_court(court: Court) -> Court:
    # UPDATE: изменяет данные корта (нужен court.id).
    if court.id is None:
        raise ValueError("Нельзя обновить корт без id")

    with PostgresDriver() as db:
        db.update(
            Court.TABLE_NAME,
            _court_to_dict(court),
            where="id = %s",
            where_params=(court.id,),
        )

    return court


def delete_court(court_id: int) -> bool:
    # DELETE: удаляет корт по id.
    with PostgresDriver() as db:
        bookings_count = db.count(Booking.TABLE_NAME, where="court_id = %s", params=(court_id,))
        if bookings_count > 0:
            raise ValueError(
                f"У корта id={court_id} есть бронирования ({bookings_count}). "
                "Сначала удалите брони."
            )

        deleted = db.delete(Court.TABLE_NAME, where="id = %s", where_params=(court_id,))
        return deleted > 0


# --- Бронирования (bookings): CREATE, READ, UPDATE, DELETE ---


def _validate_booking_time(start_hour: int, duration_hours: int) -> None:
    # Проверка: длительность >= 1, начало не раньше 8:00, конец не позже 23:00.
    if duration_hours < 1:
        raise ValueError("Длительность брони должна быть не меньше 1 часа")
    if start_hour < Booking.OPEN_HOUR:
        raise ValueError(f"Начало не раньше {Booking.OPEN_HOUR}:00, получено: {start_hour}")
    end_hour = start_hour + duration_hours
    if end_hour > Booking.CLOSE_HOUR:
        raise ValueError(
            f"Бронь {start_hour}:00 + {duration_hours} ч. выходит за {Booking.CLOSE_HOUR}:00 "
            f"(окончание {end_hour}:00)"
        )


def _is_court_busy(
    db: PostgresDriver,
    court_id: int,
    booking_date: date,
    start_hour: int,
    duration_hours: int,
    exclude_booking_id: int | None = None,
) -> bool:
    # True — на этом корте в эту дату есть пересечение по времени с другой бронью.
    # Один клиент может бронировать несколько кортов одновременно — проверяем только court_id.
    new_end = start_hour + duration_hours
    where = (
        "court_id = %s AND booking_date = %s "
        "AND start_hour < %s "
        "AND start_hour + duration_hours > %s"
    )
    params: list = [court_id, booking_date, new_end, start_hour]

    if exclude_booking_id is not None:
        where += " AND id != %s"
        params.append(exclude_booking_id)

    return db.count(Booking.TABLE_NAME, where=where, params=params) > 0


def create_booking(
    user_id: int,
    court_id: int,
    booking_date: date,
    start_hour: int,
    duration_hours: int = 1,
) -> Booking:
    # CREATE: новая бронь. duration_hours — сколько часов подряд (по умолчанию 1).
    ensure_tables()
    _validate_booking_time(start_hour, duration_hours)

    booking = Booking(
        user_id=user_id,
        court_id=court_id,
        booking_date=booking_date,
        start_hour=start_hour,
        duration_hours=duration_hours,
    )

    with PostgresDriver() as db:
        if db.select_one(User.TABLE_NAME, where="id = %s", params=(user_id,)) is None:
            raise ValueError(f"Клиент с id={user_id} не найден")

        court_row = db.select_one(Court.TABLE_NAME, where="id = %s", params=(court_id,))
        if court_row is None:
            raise ValueError(f"Корт с id={court_id} не найден")
        if not court_row["is_active"]:
            raise ValueError(f"Корт id={court_id} недоступен для брони (is_active=False)")

        if _is_court_busy(db, court_id, booking_date, start_hour, duration_hours):
            end = start_hour + duration_hours
            raise ValueError(
                f"Корт {court_id} уже занят {_fmt_date(booking_date)} "
                f"в интервале {start_hour}:00–{end}:00"
            )

        row = db.insert(Booking.TABLE_NAME, _booking_to_dict(booking))
        booking.id = row["id"]

    return booking


def get_booking(booking_id: int) -> Booking | None:
    # READ: одна бронь по id или None.
    with PostgresDriver() as db:
        row = db.select_one(Booking.TABLE_NAME, where="id = %s", params=(booking_id,))
    return _row_to_booking(row) if row else None


def list_bookings(
    user_id: int | None = None,
    court_id: int | None = None,
    booking_date: date | None = None,
) -> list[Booking]:
    # READ: список броней; фильтры необязательны (можно комбинировать).
    conditions: list[str] = []  # части условия WHERE
    params: list = []           # значения для %s в том же порядке

    if user_id is not None:
        conditions.append("user_id = %s")
        params.append(user_id)
    if court_id is not None:
        conditions.append("court_id = %s")
        params.append(court_id)
    if booking_date is not None:
        conditions.append("booking_date = %s")
        params.append(booking_date)

    # Склеиваем условия через AND, например: "user_id = %s AND court_id = %s"
    where = " AND ".join(conditions) if conditions else None

    with PostgresDriver() as db:
        rows = db.select(
            Booking.TABLE_NAME,
            where=where,
            params=params or None,
            order_by="booking_date, start_hour",
        )

    return [_row_to_booking(row) for row in rows]


def update_booking(booking: Booking) -> Booking:
    # UPDATE: изменяет бронь (нужен booking.id).
    if booking.id is None:
        raise ValueError("Нельзя обновить бронь без id")

    _validate_booking_time(booking.start_hour, booking.duration_hours)

    with PostgresDriver() as db:
        if _is_court_busy(
            db,
            booking.court_id,
            booking.booking_date,
            booking.start_hour,
            booking.duration_hours,
            exclude_booking_id=booking.id,
        ):
            end = booking.end_hour
            raise ValueError(
                f"Корт {booking.court_id} уже занят "
                f"{_fmt_date(booking.booking_date)} в интервале {booking.start_hour}:00–{end}:00"
            )

        db.update(
            Booking.TABLE_NAME,
            _booking_to_dict(booking),
            where="id = %s",
            where_params=(booking.id,),
        )

    return booking


def delete_booking(booking_id: int) -> bool:
    # DELETE: удаляет бронь по id.
    with PostgresDriver() as db:
        deleted = db.delete(Booking.TABLE_NAME, where="id = %s", where_params=(booking_id,))
        return deleted > 0


# --- Демонстрация при запуске файла ---


def _format_user(user: User) -> str:
    # Красивый текст клиента для print в консоли.
    return f"id={user.id} {user.first_name} {user.last_name} ({user.email})"


def _format_booking(booking: Booking) -> str:
    # Красивый текст брони для print в консоли.
    return (
        f"id={booking.id} клиент={booking.user_id} корт={booking.court_id} "
        f"{_fmt_date(booking.booking_date)} {booking.start_hour}:00–{booking.end_hour}:00 "
        f"({booking.duration_hours} ч.)"
    )


def run_demo() -> None:
    # Учебный сценарий: таблицы → корты → клиент → бронь → изменение → удаление.
    print("=== Подготовка базы ===")
    ensure_tables()

    added = seed_courts_if_empty(10)
    if added:
        print(f"  Добавлено кортов: {added}")

    print("\n=== Клиенты ===")
    client = create_client("Анна", "Иванова", "anna@mail.ru", "+79001111111")
    print("Создан:", _format_user(client))

    # Меняем email в объекте и сохраняем в БД
    client.email = "anna.new@mail.ru"
    update_client(client)
    print("После изменения email:", _format_user(get_client(client.id)))

    print("\n=== Бронирование ===")
    booking = create_booking(
        user_id=client.id,
        court_id=1,
        booking_date=date.today(),
        start_hour=10,
        duration_hours=2,
    )
    print("Создано:", _format_booking(booking))

    booking.start_hour = 14
    booking.duration_hours = 1
    update_booking(booking)
    print("После изменения времени:", _format_booking(get_booking(booking.id)))

    print("\nВсе брони клиента:")
    for item in list_bookings(user_id=client.id):
        print(" ", _format_booking(item))

    print("\n=== Удаление брони ===")
    delete_booking(booking.id)
    print("Бронь удалена, осталось:", len(list_bookings(user_id=client.id)))


if __name__ == "__main__":
    # Этот блок выполняется только при прямом запуске: python backend.py
    # При import backend из другого файла run_demo() сама не вызовется.
    run_demo()
