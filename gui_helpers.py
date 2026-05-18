# gui_helpers.py — общие мелочи интерфейса (не бизнес-логика и не работа с БД).
#
# Зачем отдельный файл: booking_gui.py и booking_gantt_panel.py используют одни и те же
# вещи (календарь tkcalendar, формат даты ДД.ММ.ГГГГ, «зебра» в таблицах, подписи кортов).
# Чтобы не копировать код в двух файлах, он собран здесь. Удалять файл не обязательно —
# при желании функции можно перенести в booking_gui.py, но тогда gantt снова начнёт
# дублировать или импортировать весь главный модуль.

from __future__ import annotations

from datetime import date, datetime

import tkinter as tk
from tkinter import ttk
from tkcalendar import DateEntry

DISPLAY_DATE_FMT = "%d.%m.%Y"


def format_display_date(value: date) -> str:
    return value.strftime(DISPLAY_DATE_FMT)


def parse_display_date(text: str) -> date:
    text = text.strip()
    if not text:
        raise ValueError("Дата не указана")
    try:
        return datetime.strptime(text, DISPLAY_DATE_FMT).date()
    except ValueError as exc:
        raise ValueError(
            f"Неверная дата «{text}». Используйте ДД.ММ.ГГГГ (например, 18.05.2026)"
        ) from exc


def format_display_date_value(value: date | str | None) -> str:
    if value is None:
        return ""
    if isinstance(value, date):
        return format_display_date(value)
    if isinstance(value, str):
        return format_display_date(parse_display_date(value))
    return str(value)


def create_date_picker(parent: tk.Misc, *, initial: date | None = None) -> DateEntry:
    # Выпадающий календарь; дата в поле в формате ДД.ММ.ГГГГ.
    picker = DateEntry(parent, width=12, date_pattern="dd.mm.yyyy")
    if initial is not None:
        picker.set_date(initial)
    return picker


def get_date_picker_value(picker: DateEntry) -> date:
    return picker.get_date()


def set_date_picker_value(picker: DateEntry, value: date) -> None:
    picker.set_date(value)


def configure_tree_stripes(tree: ttk.Treeview) -> None:
    # Чередование белой и светло-серой строки в таблице.
    tree.tag_configure("stripe_a", background="#FFFFFF")
    tree.tag_configure("stripe_b", background="#F0F0F0")


def stripe_tag_for_index(index: int) -> str:
    return "stripe_a" if index % 2 == 0 else "stripe_b"


def court_row_label(name: str, description: str, *, is_active: bool = True) -> str:
    desc = (description or "").strip()
    text = f"{name} — {desc}" if desc else name
    if not is_active:
        text += " (закрыт)"
    return text


def court_combo_label(court_id: int, name: str, description: str) -> str:
    desc = (description or "").strip()
    label = f"{name} — {desc}" if desc else name
    return f"{court_id}: {label}"
