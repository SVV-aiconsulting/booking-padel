# booking_gantt_panel.py — диаграмма Ганта: корты × часы, бронь и свободные слоты.

from __future__ import annotations

import tkinter as tk
from datetime import date
from tkinter import messagebox, ttk

import backend
from gui_helpers import (
    court_combo_label,
    court_row_label,
    create_date_picker,
    format_display_date,
    get_date_picker_value,
    set_date_picker_value,
)
from models.booking import Booking

# Цвета сетки
COLOR_FREE = "#FFFACD"       # свободный слот — светло-жёлтый
COLOR_BOOKED = "#A8A8A8"     # занято — серый
COLOR_INACTIVE = "#E8E8E8"   # корт недоступен
COLOR_HEADER = "#F0F0F0"
COLOR_GRID = "#BBBBBB"
COLOR_BOOKED_TEXT = "#222222"


class NewClientDialog(tk.Toplevel):
    # Быстрое добавление клиента из окна бронирования (Расписание).

    def __init__(self, parent: tk.Misc, *, on_created) -> None:
        super().__init__(parent)
        self.title("Новый клиент")
        self.resizable(False, False)
        self.grab_set()
        self.transient(parent)
        self._on_created = on_created

        grid = ttk.Frame(self, padding=12)
        grid.pack(fill=tk.BOTH, expand=True)

        fields = [
            ("first_name", "Имя"),
            ("last_name", "Фамилия"),
            ("email", "Email"),
            ("phone", "Телефон"),
        ]
        self._entries: dict[str, ttk.Entry] = {}
        for row, (key, label) in enumerate(fields):
            ttk.Label(grid, text=label + ":").grid(row=row, column=0, sticky="w", padx=(0, 8), pady=4)
            entry = ttk.Entry(grid, width=34)
            entry.grid(row=row, column=1, sticky="ew", pady=4)
            self._entries[key] = entry

        btns = ttk.Frame(grid)
        btns.grid(row=len(fields), column=0, columnspan=2, pady=(12, 0), sticky="e")
        ttk.Button(btns, text="Сохранить", command=self._save).pack(side=tk.LEFT, padx=4)
        ttk.Button(btns, text="Отмена", command=self.destroy).pack(side=tk.LEFT, padx=4)

        grid.columnconfigure(1, weight=1)
        self._entries["first_name"].focus_set()
        self.bind("<Escape>", lambda _e: self.destroy())

    def _save(self) -> None:
        first_name = self._entries["first_name"].get().strip()
        last_name = self._entries["last_name"].get().strip()
        email = self._entries["email"].get().strip()
        phone = self._entries["phone"].get().strip()
        if not first_name or not last_name:
            messagebox.showwarning("Новый клиент", "Укажите имя и фамилию.", parent=self)
            return
        if not email:
            messagebox.showwarning("Новый клиент", "Укажите email.", parent=self)
            return
        try:
            user = backend.create_client(first_name, last_name, email, phone)
            display = f"{user.id}: {user.first_name} {user.last_name}"
            self._on_created(display, user.id)
            self.destroy()
        except Exception as exc:
            messagebox.showerror("Новый клиент", str(exc), parent=self)


CELL_WIDTH = 88
ROW_HEIGHT = 46
HEADER_HEIGHT = 32
LABEL_WIDTH = 240


class BookingEditDialog(tk.Toplevel):
    # Окно создания или редактирования брони (из Ганта или формы).

    def __init__(
        self,
        parent: tk.Misc,
        *,
        booking_date: date,
        user_map: dict[str, int],
        court_map: dict[str, int],
        booking: backend.Booking | None = None,
        court_id: int | None = None,
        start_hour: int | None = None,
        on_saved,
    ) -> None:
        super().__init__(parent)
        self.title("Бронирование" if booking else "Новая бронь")
        self.resizable(False, False)
        self.grab_set()
        self.transient(parent)

        self._booking = booking
        self._booking_date = booking_date
        self._user_map = user_map
        self._court_map = court_map
        self._on_saved = on_saved
        self._parent_window = parent

        grid = ttk.Frame(self, padding=12)
        grid.pack(fill=tk.BOTH, expand=True)

        ttk.Label(grid, text="Дата:").grid(row=0, column=0, sticky="w", pady=4)
        ttk.Label(grid, text=format_display_date(booking_date)).grid(row=0, column=1, sticky="w", pady=4)

        ttk.Label(grid, text="Клиент:").grid(row=1, column=0, sticky="w", pady=4)
        client_row = ttk.Frame(grid)
        client_row.grid(row=1, column=1, sticky="ew", pady=4)
        self.user_combo = ttk.Combobox(client_row, width=28, state="readonly")
        self.user_combo.pack(side=tk.LEFT, fill=tk.X, expand=True)
        ttk.Button(client_row, text="Новый…", command=self._open_new_client).pack(side=tk.LEFT, padx=(6, 0))
        self.user_combo["values"] = list(user_map.keys())

        ttk.Label(grid, text="Корт:").grid(row=2, column=0, sticky="w", pady=4)
        self.court_combo = ttk.Combobox(grid, width=34, state="readonly")
        self.court_combo["values"] = list(court_map.keys())
        self.court_combo.grid(row=2, column=1, sticky="ew", pady=4)

        ttk.Label(grid, text=f"Начало (час {Booking.OPEN_HOUR}–{Booking.LAST_START_HOUR}):").grid(
            row=3, column=0, sticky="w", pady=4
        )
        self.start_hour = ttk.Spinbox(
            grid, from_=Booking.OPEN_HOUR, to=Booking.LAST_START_HOUR, width=8
        )
        self.start_hour.grid(row=3, column=1, sticky="w", pady=4)

        ttk.Label(grid, text="Длительность (часов):").grid(row=4, column=0, sticky="w", pady=4)
        self.duration = ttk.Spinbox(
            grid, from_=1, to=Booking.CLOSE_HOUR - Booking.OPEN_HOUR, width=8
        )
        self.duration.grid(row=4, column=1, sticky="w", pady=4)
        self.duration.set(1)

        if booking:
            user_key = next(k for k, v in user_map.items() if v == booking.user_id)
            court_key = next(k for k, v in court_map.items() if v == booking.court_id)
            self.user_combo.set(user_key)
            self.court_combo.set(court_key)
            self.start_hour.set(booking.start_hour)
            self.duration.set(booking.duration_hours)
        else:
            if court_id is not None:
                court_key = next(k for k, v in court_map.items() if v == court_id)
                self.court_combo.set(court_key)
            if start_hour is not None:
                self.start_hour.set(start_hour)

        btns = ttk.Frame(grid)
        btns.grid(row=5, column=0, columnspan=2, pady=(12, 0), sticky="e")
        ttk.Button(btns, text="Сохранить", command=self._save).pack(side=tk.LEFT, padx=4)
        if booking:
            ttk.Button(btns, text="Удалить", command=self._delete).pack(side=tk.LEFT, padx=4)
        ttk.Button(btns, text="Отмена", command=self.destroy).pack(side=tk.LEFT, padx=4)

        grid.columnconfigure(1, weight=1)
        self.bind("<Escape>", lambda _e: self.destroy())

    def _open_new_client(self) -> None:
        def on_created(display_key: str, user_id: int) -> None:
            self._user_map[display_key] = user_id
            self.user_combo["values"] = list(self._user_map.keys())
            self.user_combo.set(display_key)

        NewClientDialog(self._parent_window, on_created=on_created)

    def _read_booking(self) -> backend.Booking:
        user_key = self.user_combo.get()
        court_key = self.court_combo.get()
        if not user_key or not court_key:
            raise ValueError("Выберите клиента и корт")
        return backend.Booking(
            user_id=self._user_map[user_key],
            court_id=self._court_map[court_key],
            booking_date=self._booking_date,
            start_hour=int(self.start_hour.get()),
            duration_hours=int(self.duration.get()),
            booking_id=self._booking.id if self._booking else None,
        )

    def _save(self) -> None:
        try:
            item = self._read_booking()
            if self._booking:
                backend.update_booking(item)
            else:
                backend.create_booking(
                    item.user_id,
                    item.court_id,
                    item.booking_date,
                    item.start_hour,
                    item.duration_hours,
                )
            self._on_saved()
            self.destroy()
        except Exception as exc:
            messagebox.showerror("Ошибка", str(exc), parent=self)

    def _delete(self) -> None:
        if not self._booking or self._booking.id is None:
            return
        if not messagebox.askyesno("Удаление", "Удалить эту бронь?", parent=self):
            return
        try:
            backend.delete_booking(self._booking.id)
            self._on_saved()
            self.destroy()
        except Exception as exc:
            messagebox.showerror("Ошибка", str(exc), parent=self)


class GanttPanel(ttk.Frame):
    # Вкладка с диаграммой Ганта.

    def __init__(
        self,
        parent: tk.Misc,
        *,
        status_callback,
        on_data_changed=None,
    ) -> None:
        super().__init__(parent, padding=8)
        self._status = status_callback
        self._on_data_changed = on_data_changed
        self._courts: list[backend.Court] = []
        self._bookings: list[backend.Booking] = []
        self._user_map: dict[str, int] = {}
        self._court_map: dict[str, int] = {}
        self._selected_date = date.today()
        self._hours = list(range(Booking.OPEN_HOUR, Booking.CLOSE_HOUR))

        self._build_ui()
        self.reload()

    def _build_ui(self) -> None:
        top = ttk.Frame(self)
        top.pack(fill=tk.X, pady=(0, 8))

        ttk.Label(top, text="Дата:").pack(side=tk.LEFT, padx=(0, 6))
        self.date_picker = create_date_picker(top, initial=self._selected_date)
        self.date_picker.pack(side=tk.LEFT, padx=(0, 8))

        ttk.Button(top, text="Показать", command=self.reload).pack(side=tk.LEFT, padx=(0, 12))

        ttk.Label(top, text="■", foreground=COLOR_BOOKED).pack(side=tk.LEFT)
        ttk.Label(top, text=" занято").pack(side=tk.LEFT, padx=(2, 12))
        ttk.Label(top, text="■", foreground=COLOR_FREE).pack(side=tk.LEFT)
        ttk.Label(top, text=" свободно").pack(side=tk.LEFT, padx=(2, 12))
        ttk.Label(top, text="Клик по ячейке — новая бронь; по серой — изменить").pack(side=tk.LEFT)

        canvas_frame = ttk.Frame(self)
        canvas_frame.pack(fill=tk.BOTH, expand=True)

        self._canvas = tk.Canvas(canvas_frame, bg="white", highlightthickness=0)
        y_scroll = ttk.Scrollbar(canvas_frame, orient=tk.VERTICAL, command=self._canvas.yview)
        x_scroll = ttk.Scrollbar(canvas_frame, orient=tk.HORIZONTAL, command=self._canvas.xview)
        self._canvas.configure(yscrollcommand=y_scroll.set, xscrollcommand=x_scroll.set)

        self._canvas.grid(row=0, column=0, sticky="nsew")
        y_scroll.grid(row=0, column=1, sticky="ns")
        x_scroll.grid(row=1, column=0, sticky="ew")
        canvas_frame.rowconfigure(0, weight=1)
        canvas_frame.columnconfigure(0, weight=1)

        self._canvas.bind("<Button-1>", self._on_click)

    def _load_maps(self) -> None:
        users = backend.list_clients()
        courts = backend.list_courts()
        self._user_map = {f"{u.id}: {u.first_name} {u.last_name}": u.id for u in users}
        self._court_map = {
            court_combo_label(c.id, c.name, c.description or ""): c.id for c in courts
        }

    def reload(self) -> None:
        try:
            self._status("Загрузка диаграммы…")
            self._selected_date = get_date_picker_value(self.date_picker)
            set_date_picker_value(self.date_picker, self._selected_date)

            self._load_maps()
            self._courts = backend.list_courts()
            self._bookings = backend.list_bookings(booking_date=self._selected_date)
            self._draw()
            self._status("Диаграмма обновлена")
        except Exception as exc:
            self._status("Ошибка")
            messagebox.showerror("Расписание", str(exc))

    def _draw(self) -> None:
        canvas = self._canvas
        canvas.delete("all")

        hours = self._hours
        courts = self._courts
        users_by_id = {uid: name for name, uid in self._user_map.items()}

        total_w = LABEL_WIDTH + len(hours) * CELL_WIDTH
        total_h = HEADER_HEIGHT + max(len(courts), 1) * ROW_HEIGHT
        canvas.config(scrollregion=(0, 0, total_w + 20, total_h + 20))

        # Заголовок: угол
        canvas.create_rectangle(0, 0, LABEL_WIDTH, HEADER_HEIGHT, fill=COLOR_HEADER, outline=COLOR_GRID)
        canvas.create_text(8, HEADER_HEIGHT / 2, text="Корт", anchor="w", font=("Segoe UI", 9, "bold"))

        for col, hour in enumerate(hours):
            x = LABEL_WIDTH + col * CELL_WIDTH
            canvas.create_rectangle(x, 0, x + CELL_WIDTH, HEADER_HEIGHT, fill=COLOR_HEADER, outline=COLOR_GRID)
            canvas.create_text(
                x + CELL_WIDTH / 2,
                HEADER_HEIGHT / 2,
                text=f"{hour:02d}:00",
                font=("Segoe UI", 8),
            )

        for row, court in enumerate(courts):
            y = HEADER_HEIGHT + row * ROW_HEIGHT
            canvas.create_rectangle(0, y, LABEL_WIDTH, y + ROW_HEIGHT, fill=COLOR_HEADER, outline=COLOR_GRID)
            label = court_row_label(court.name, court.description or "", is_active=court.is_active)
            canvas.create_text(
                8,
                y + ROW_HEIGHT / 2,
                text=label,
                anchor="w",
                font=("Segoe UI", 8),
                width=LABEL_WIDTH - 12,
            )

            base_color = COLOR_FREE if court.is_active else COLOR_INACTIVE
            for col, hour in enumerate(hours):
                x = LABEL_WIDTH + col * CELL_WIDTH
                canvas.create_rectangle(
                    x,
                    y,
                    x + CELL_WIDTH,
                    y + ROW_HEIGHT,
                    fill=base_color,
                    outline=COLOR_GRID,
                    tags=("cell", f"court{court.id}", f"hour{hour}"),
                )

            for booking in self._bookings:
                if booking.court_id != court.id:
                    continue
                x1 = LABEL_WIDTH + (booking.start_hour - Booking.OPEN_HOUR) * CELL_WIDTH
                x2 = LABEL_WIDTH + (booking.end_hour - Booking.OPEN_HOUR) * CELL_WIDTH
                canvas.create_rectangle(
                    x1 + 1,
                    y + 2,
                    x2 - 1,
                    y + ROW_HEIGHT - 2,
                    fill=COLOR_BOOKED,
                    outline=COLOR_GRID,
                    tags=("booking", str(booking.id)),
                )
                client_label = users_by_id.get(booking.user_id, f"#{booking.user_id}")
                max_chars = max(12, int((x2 - x1) // 7))
                if len(client_label) > max_chars:
                    client_label = client_label[: max_chars - 1] + "…"
                canvas.create_text(
                    (x1 + x2) / 2,
                    y + ROW_HEIGHT / 2,
                    text=client_label,
                    fill=COLOR_BOOKED_TEXT,
                    font=("Segoe UI", 8),
                    tags=("booking", str(booking.id)),
                )

    def _find_booking(self, court_id: int, hour: int) -> backend.Booking | None:
        for booking in self._bookings:
            if booking.court_id == court_id and booking.start_hour <= hour < booking.end_hour:
                return booking
        return None

    def _on_click(self, event: tk.Event) -> None:
        if not self._courts:
            messagebox.showinfo("Расписание", "Нет кортов. Добавьте корты на вкладке «Корты».")
            return

        cx = self._canvas.canvasx(event.x)
        cy = self._canvas.canvasy(event.y)

        if cy < HEADER_HEIGHT or cx < LABEL_WIDTH:
            return

        row = int((cy - HEADER_HEIGHT) // ROW_HEIGHT)
        col = int((cx - LABEL_WIDTH) // CELL_WIDTH)
        if row < 0 or row >= len(self._courts) or col < 0 or col >= len(self._hours):
            return

        court = self._courts[row]
        hour = self._hours[col]

        if not court.is_active:
            messagebox.showwarning("Расписание", f"Корт «{court.name}» недоступен для брони.")
            return

        if not self._user_map:
            messagebox.showwarning("Расписание", "Нет клиентов. Добавьте клиента на вкладке «Клиенты».")
            return

        booking = None
        closest = self._canvas.find_closest(cx, cy)
        if closest:
            tags = self._canvas.gettags(closest[0])
            if "booking" in tags:
                bid = next((t for t in tags if t.isdigit()), None)
                if bid:
                    booking = backend.get_booking(int(bid))

        if booking is None:
            booking = self._find_booking(court.id, hour)

        def after_save() -> None:
            self.reload()
            if self._on_data_changed:
                self._on_data_changed()

        if booking:
            BookingEditDialog(
                self,
                booking_date=self._selected_date,
                user_map=self._user_map,
                court_map=self._court_map,
                booking=booking,
                on_saved=after_save,
            )
        else:
            BookingEditDialog(
                self,
                booking_date=self._selected_date,
                user_map=self._user_map,
                court_map=self._court_map,
                court_id=court.id,
                start_hour=hour,
                on_saved=after_save,
            )