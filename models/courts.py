# Учебная модель корта для мини-системы бронирования падел-кортов в спортивном клубе.
# Файл описывает, какие данные хранятся об одном корте в программе на Python.
# Позже эти же поля появятся в таблице courts в PostgreSQL.
#
# Пример будущей таблицы в базе (для ориентира, создавать её будете отдельно):
#   courts
#     id           — уникальный номер корта (генерирует база)
#     name         — название или номер корта (для отображения клиенту)
#     description  — краткое описание (крытый, открытый и т.п.)
#     is_active    — можно ли сейчас бронировать этот корт (да/нет)


class Court:
    # Класс Court = один падел-корт в клубе.
    # Из объекта этого класса потом можно собрать словарь для postgres_driver.insert("courts", ...).

    # Имя таблицы в PostgreSQL — константа класса, чтобы не писать строку "courts" вручную везде
    TABLE_NAME = "courts"

    # Метаданные для postgres_driver.create_table_from_model
    PK_COLUMN = "id"
    PK_INIT_PARAM = "court_id"

    def __init__(
        self,
        name: str,
        description: str = "",
        is_active: bool = True,
        court_id: int | None = None,
    ):
        # Конструктор: вызывается при создании корта в коде, например:
        #   court = Court(
        #       name="Корт 1",
        #       description="Крытый корт с освещением",
        #       is_active=True,
        #   )

        # id — номер записи в базе; None, если корт ещё не сохраняли через insert
        self.id = court_id

        # name — как корт называется в интерфейсе (номер или короткое имя)
        self.name = name

        # description — дополнительная информация для клиента; можно оставить пустой
        self.description = description

        # is_active — True: корт доступен для брони; False: временно закрыт (ремонт и т.д.)
        self.is_active = is_active
