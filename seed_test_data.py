# seed_test_data.py — заполнение базы тестовыми данными для учебного проекта.
# Запуск: python seed_test_data.py
#
# 10 кортов, 10 клиентов, 50 броней (18.05.2026 — 24.05.2026).
# Равномерно по дням и клиентам; есть брони на 1 и 2 часа;
# иногда один клиент занимает несколько кортов в одно время.

from datetime import date, timedelta

from postgres_driver import PostgresDriver
from models.booking import Booking
from models.courts import Court
from models.users import User

from backend import _is_court_busy, ensure_tables

WEEK_START = date(2026, 5, 18)
WEEK_DAYS = 7

COURTS_COUNT = 10
BOOKINGS_COUNT = 50

TEST_CLIENTS = [
    ("Анна", "Иванова", "anna@mail.ru", "+79001110001"),
    ("Борис", "Петров", "boris@mail.ru", "+79001110002"),
    ("Виктория", "Сидорова", "vika@mail.ru", "+79001110003"),
    ("Глеб", "Козлов", "gleb@mail.ru", "+79001110004"),
    ("Дарья", "Новикова", "darya@mail.ru", "+79001110005"),
    ("Егор", "Морозов", "egor@mail.ru", "+79001110006"),
    ("Жанна", "Волкова", "zhanna@mail.ru", "+79001110007"),
    ("Илья", "Соколов", "ilya@mail.ru", "+79001110008"),
    ("Ксения", "Лебедева", "ksenia@mail.ru", "+79001110009"),
    ("Леонид", "Кузнецов", "leonid@mail.ru", "+79001110010"),
]

# Варианты описания кортов (не менять)
COURT_DESCRIPTIONS = [
    "открытый корт",
    "крытый корт",
    "крытый премиум",
]

# По 7–8 броней на день (сумма = 50)
BOOKINGS_PER_DAY = [8, 7, 7, 7, 7, 7, 7]

# Несколько «корпоративных» слотов: один клиент, несколько кортов, одно время (не в первый день)
MULTI_COURT_SLOTS: list[tuple[int, int, int, int, list[int]]] = [
    # (индекс клиента, смещение дня, час, длительность, номера кортов 1–10)
    (2, 2, 14, 2, [5, 6]),
    (6, 4, 11, 1, [1, 2, 3]),
    (8, 6, 16, 1, [9, 10]),
]


def court_description_for_number(number: int) -> str:
    # 1–4 открытый, 5–8 крытый, 9–10 премиум
    if number <= 4:
        return COURT_DESCRIPTIONS[0]
    if number <= 8:
        return COURT_DESCRIPTIONS[1]
    return COURT_DESCRIPTIONS[2]


def clear_tables() -> None:
    with PostgresDriver() as db:
        db.truncate_table(Booking.TABLE_NAME, restart_identity=True)
        db.truncate_table(Court.TABLE_NAME, restart_identity=True, cascade=True)
        db.truncate_table(User.TABLE_NAME, restart_identity=True, cascade=True)
    print("Таблицы очищены: bookings, courts, users")


def _booking_date(day_offset: int) -> date:
    return WEEK_START + timedelta(days=day_offset)


def _try_insert_booking(
    db: PostgresDriver,
    client_ids: list[int],
    court_ids: list[int],
    user_index: int,
    court_number: int,
    day_offset: int,
    start_hour: int,
    duration_hours: int,
) -> bool:
    booking_date = _booking_date(day_offset)
    court_id = court_ids[court_number - 1]
    if start_hour + duration_hours > Booking.CLOSE_HOUR:
        return False
    if _is_court_busy(db, court_id, booking_date, start_hour, duration_hours):
        return False

    db.insert(
        Booking.TABLE_NAME,
        {
            "user_id": client_ids[user_index],
            "court_id": court_id,
            "booking_date": booking_date,
            "start_hour": start_hour,
            "duration_hours": duration_hours,
        },
        returning=False,
    )
    return True


def _insert_multi_court_bookings(
    db: PostgresDriver,
    client_ids: list[int],
    court_ids: list[int],
    day_count: list[int],
    client_count: list[int],
) -> int:
    created = 0
    for user_index, day_offset, start_hour, duration, court_numbers in MULTI_COURT_SLOTS:
        for court_number in court_numbers:
            if _try_insert_booking(
                db,
                client_ids,
                court_ids,
                user_index,
                court_number,
                day_offset,
                start_hour,
                duration,
            ):
                created += 1
                day_count[day_offset] += 1
                client_count[user_index] += 1
    return created


def _pick_client(client_count: list[int]) -> int:
    # Клиент с наименьшим числом броней (цель — по 5 на каждого)
    return min(range(len(client_count)), key=lambda i: (client_count[i], i))


def _pick_day(day_count: list[int]) -> int:
    # День, где ещё не набрана дневная квота
    candidates = [
        d for d in range(WEEK_DAYS) if day_count[d] < BOOKINGS_PER_DAY[d]
    ]
    if not candidates:
        return min(range(WEEK_DAYS), key=lambda d: day_count[d])
    return min(candidates, key=lambda d: (day_count[d] / BOOKINGS_PER_DAY[d], d))


def fill_all_data() -> None:
    with PostgresDriver() as db:
        court_ids: list[int] = []
        for number in range(1, COURTS_COUNT + 1):
            row = db.insert(
                Court.TABLE_NAME,
                {
                    "name": f"Корт {number}",
                    "description": court_description_for_number(number),
                    "is_active": True,
                },
            )
            court_ids.append(row["id"])
        print(f"Кортов создано: {len(court_ids)}")

        client_ids: list[int] = []
        for first_name, last_name, email, phone in TEST_CLIENTS:
            row = db.insert(
                User.TABLE_NAME,
                {
                    "first_name": first_name,
                    "last_name": last_name,
                    "email": email,
                    "phone": phone,
                },
            )
            client_ids.append(row["id"])
        print(f"Клиентов создано: {len(client_ids)}")

        day_count = [0] * WEEK_DAYS
        client_count = [0] * len(client_ids)
        created = _insert_multi_court_bookings(db, client_ids, court_ids, day_count, client_count)

        attempt = 0
        while created < BOOKINGS_COUNT:
            if attempt > 5000:
                raise RuntimeError("Не удалось создать 50 броней без пересечений")

            user_index = _pick_client(client_count)
            day_offset = _pick_day(day_count)
            court_number = (created + day_offset + user_index) % COURTS_COUNT + 1
            duration = 2 if (created + day_offset) % 4 == 0 else 1

            hour_base = Booking.OPEN_HOUR + (attempt + court_number + day_offset * 2) % 12
            inserted = False
            for hour_try in range(16):
                start_hour = hour_base + hour_try
                if start_hour + duration > Booking.CLOSE_HOUR:
                    continue
                if _try_insert_booking(
                    db,
                    client_ids,
                    court_ids,
                    user_index,
                    court_number,
                    day_offset,
                    start_hour,
                    duration,
                ):
                    created += 1
                    day_count[day_offset] += 1
                    client_count[user_index] += 1
                    inserted = True
                    break

            if not inserted:
                court_number = (court_number % COURTS_COUNT) + 1

            attempt += 1

        print(f"Бронирований создано: {created}")


def print_summary() -> None:
    with PostgresDriver() as db:
        users_n = db.count(User.TABLE_NAME)
        courts_n = db.count(Court.TABLE_NAME)
        bookings_n = db.count(Booking.TABLE_NAME)

    week_end = WEEK_START + timedelta(days=WEEK_DAYS - 1)
    print("\n--- Итого в базе ---")
    print(f"  users:    {users_n}")
    print(f"  courts:   {courts_n}")
    print(f"  bookings: {bookings_n}")
    print(f"  Период броней: {WEEK_START.strftime('%d.%m.%Y')} — {week_end.strftime('%d.%m.%Y')}")


def main() -> None:
    print("=== Подготовка таблиц ===")
    ensure_tables()

    print("\n=== Очистка старых данных ===")
    clear_tables()

    print("\n=== Заполнение тестовыми данными ===")
    fill_all_data()

    print_summary()
    print("\nГотово.")


if __name__ == "__main__":
    main()
