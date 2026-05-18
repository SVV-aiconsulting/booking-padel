# Учебная модель пользователя (клиента) для мини-системы бронирования.
# Файл описывает, какие данные хранятся об одном клиенте в программе на Python.
# Позже эти же поля появятся в таблице users в PostgreSQL.
#
# Пример будущей таблицы в базе (для ориентира, создавать её будете отдельно):
#   users
#     id          — уникальный номер клиента (генерирует база)
#     first_name  — имя
#     last_name   — фамилия
#     email       — почта
#     phone       — телефон


class User:
    # Класс User = один клиент в системе бронирования.
    # Из объекта этого класса потом можно собрать словарь для postgres_driver.insert("users", ...).

    # Имя таблицы в PostgreSQL — константа класса, чтобы не писать строку "users" вручную везде
    TABLE_NAME = "users"

    # Метаданные для postgres_driver.create_table_from_model (не обязательны в других проектах)
    PK_COLUMN = "id"
    PK_INIT_PARAM = "user_id"  # параметр __init__ → столбец id в БД

    def __init__(
        self,
        first_name: str,
        last_name: str,
        email: str,
        phone: str = "",
        user_id: int | None = None,
    ):
        # Конструктор: вызывается при создании клиента в коде, например:
        #   client = User(
        #       first_name="Анна",
        #       last_name="Иванова",
        #       email="anna@mail.ru",
        #       phone="+79001234567",
        #   )

        # id — номер записи в базе; None, если клиента ещё не сохраняли через insert
        self.id = user_id

        # first_name — имя клиента
        self.first_name = first_name

        # last_name — фамилия клиента
        self.last_name = last_name

        # email — адрес почты (например, для подтверждения бронирования)
        self.email = email

        # phone — телефон; по умолчанию пустая строка, если не передали
        self.phone = phone
