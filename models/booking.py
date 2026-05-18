# Учебная модель бронирования корта в мини-системе падел-клуба.
# Одна запись = клиент забронировал один корт на период времени в конкретный день.
#
# Связи с другими таблицами (внешние ключи):
#   user_id  → users  (кто бронирует; один клиент может иметь несколько броней сразу)
#   court_id → courts (какой корт; разные корты — параллельно, один корт — без пересечений по времени)
#
# Время: целые часы с 8:00 до 23:00.
#   start_hour=10, duration_hours=2  → занято с 10:00 до 12:00 (часы 10 и 11)
#
# Пример таблицы bookings:
#   id, user_id, court_id, booking_date, start_hour, duration_hours

from datetime import date


class Booking:
    # Класс Booking = одна бронь: клиент + корт + дата + начало + длительность.

    TABLE_NAME = "bookings"

    PK_COLUMN = "id"
    PK_INIT_PARAM = "booking_id"
    FOREIGN_KEYS = {
        "user_id": ("users", "id"),
        "court_id": ("courts", "id"),
    }

    OPEN_HOUR = 8       # клуб открывается в 8:00
    CLOSE_HOUR = 23     # игра должна закончиться не позже 23:00
    LAST_START_HOUR = 22  # удобная подсказка для брони на 1 час

    def __init__(
        self,
        user_id: int,
        court_id: int,
        booking_date: date,
        start_hour: int,
        duration_hours: int = 1,
        booking_id: int | None = None,
    ):
        # duration_hours — сколько часов подряд (1, 2, 3, …)

        self.id = booking_id
        self.user_id = user_id
        self.court_id = court_id
        self.booking_date = booking_date
        self.start_hour = start_hour
        self.duration_hours = duration_hours

    @property
    def end_hour(self) -> int:
        # Час окончания (не включительно): 10 + 2 = 12 → игра до 12:00
        return self.start_hour + self.duration_hours
