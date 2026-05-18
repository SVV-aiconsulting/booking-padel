# booking_gui.py — графический интерфейс системы бронирования падел-кортов.
# Запуск: python booking_gui.py  (из venv, в папке проекта)

from __future__ import annotations

import tkinter as tk
from datetime import date
from tkinter import messagebox, ttk

from booking_gantt_panel import GanttPanel
from gui_helpers import (
    configure_tree_stripes,
    court_combo_label,
    create_date_picker,
    format_display_date_value,
    get_date_picker_value,
    set_date_picker_value,
    stripe_tag_for_index,
)
from models.booking import Booking
from postgres_driver import PostgresDriver

import backend


class BookingApp(tk.Tk):
    # Главное окно приложения.

    def __init__(self) -> None:
        super().__init__()
        self.title("Бронирование падел-кортов — учебный проект")
        self.geometry("1100x700")
        self.minsize(900, 560)

        self._build_style()
        self._build_status_bar()
        self._build_notebook()
        self._check_connection_on_start()

    # --- Общие элементы интерфейса ---

    def _build_style(self) -> None:
        style = ttk.Style(self)
        if "clam" in style.theme_names():
            style.theme_use("clam")
        elif "vista" in style.theme_names():
            style.theme_use("vista")
        style.configure("Title.TLabel", font=("Segoe UI", 11, "bold"))
        style.configure("Status.TLabel", font=("Segoe UI", 9))

    def _build_status_bar(self) -> None:
        self.status_var = tk.StringVar(value="Готово")
        bar = ttk.Label(self, textvariable=self.status_var, style="Status.TLabel", anchor="w")
        bar.pack(side=tk.BOTTOM, fill=tk.X, padx=8, pady=4)

    def _build_notebook(self) -> None:
        self.notebook = ttk.Notebook(self)
        self.notebook.pack(fill=tk.BOTH, expand=True, padx=8, pady=8)

        self.tab_db = ttk.Frame(self.notebook, padding=12)
        self.tab_users = ttk.Frame(self.notebook, padding=12)
        self.tab_courts = ttk.Frame(self.notebook, padding=12)
        self.tab_bookings = ttk.Frame(self.notebook, padding=12)
        self.tab_gantt = ttk.Frame(self.notebook, padding=4)

        self.notebook.add(self.tab_db, text="  База данных  ")
        self.notebook.add(self.tab_gantt, text="  Расписание  ")
        self.notebook.add(self.tab_users, text="  Клиенты  ")
        self.notebook.add(self.tab_courts, text="  Корты  ")
        self.notebook.add(self.tab_bookings, text="  Бронирования  ")

        self._build_tab_database()
        self._build_tab_gantt()
        self._build_tab_users()
        self._build_tab_courts()
        self._build_tab_bookings()

    def _set_status(self, text: str) -> None:
        self.status_var.set(text)
        self.update_idletasks()

    def _run_safe(self, action_name: str, callback) -> None:
        # Выполняет действие backend и показывает ошибку в окне, если что-то пошло не так.
        try:
            self._set_status(f"{action_name}…")
            callback()
            self._set_status(f"{action_name}: готово")
        except Exception as exc:
            self._set_status("Ошибка")
            messagebox.showerror("Ошибка", f"{action_name}\n\n{exc}")

    # --- Вкладка «База данных» ---

    def _build_tab_database(self) -> None:
        ttk.Label(self.tab_db, text="Работа с базой PostgreSQL", style="Title.TLabel").pack(anchor="w")

        ttk.Label(
            self.tab_db,
            text="Проверка подключения и создание таблиц (если их ещё нет в базе).",
            wraplength=700,
        ).pack(anchor="w", pady=(4, 16))

        btn_frame = ttk.Frame(self.tab_db)
        btn_frame.pack(anchor="w", fill=tk.X, pady=8)

        ttk.Button(btn_frame, text="Проверить подключение", command=self._on_test_connection).pack(
            side=tk.LEFT, padx=(0, 8)
        )
        ttk.Button(btn_frame, text="Создать таблицы (если нет)", command=self._on_ensure_tables).pack(
            side=tk.LEFT, padx=(0, 8)
        )
        ttk.Button(btn_frame, text="Обновить статистику", command=self._refresh_db_stats).pack(side=tk.LEFT)

        self.db_log = tk.Text(self.tab_db, height=12, wrap=tk.WORD, font=("Consolas", 10))
        self.db_log.pack(fill=tk.BOTH, expand=True, pady=(16, 8))

        ttk.Label(self.tab_db, text="Записей в таблицах:", style="Title.TLabel").pack(anchor="w")
        self.db_stats_var = tk.StringVar(value="—")
        ttk.Label(self.tab_db, textvariable=self.db_stats_var).pack(anchor="w", pady=4)

    def _log_db(self, message: str) -> None:
        self.db_log.insert(tk.END, message + "\n")
        self.db_log.see(tk.END)

    def _check_connection_on_start(self) -> None:
        self._on_test_connection(silent=True)

    def _on_test_connection(self, silent: bool = False) -> None:
        def work() -> None:
            ok, msg = PostgresDriver().test_connection()
            if ok:
                self._log_db(f"Подключение OK: {msg[:80]}…" if len(msg) > 80 else f"Подключение OK: {msg}")
                if not silent:
                    messagebox.showinfo("Подключение", "База данных доступна.")
            else:
                self._log_db(f"Ошибка подключения: {msg}")
                if not silent:
                    messagebox.showerror("Подключение", msg)
            self._refresh_db_stats()

        self._run_safe("Проверка подключения", work)

    def _on_ensure_tables(self) -> None:
        def work() -> None:
            self.db_log.delete("1.0", tk.END)
            backend.ensure_tables()
            self._log_db("Таблицы проверены (включая столбец duration_hours в bookings).")
            messagebox.showinfo("Таблицы", "Проверка таблиц завершена.")
            self._refresh_db_stats()

        self._run_safe("Создание таблиц", work)

    def _refresh_db_stats(self) -> None:
        try:
            with PostgresDriver() as db:
                u = db.count(backend.User.TABLE_NAME)
                c = db.count(backend.Court.TABLE_NAME)
                b = db.count(backend.Booking.TABLE_NAME)
            self.db_stats_var.set(f"  clients (users): {u}  |  courts: {c}  |  bookings: {b}")
        except Exception as exc:
            self.db_stats_var.set(f"Не удалось прочитать: {exc}")

    # --- Вкладка «Гант» ---

    def _build_tab_gantt(self) -> None:
        ttk.Label(
            self.tab_gantt,
            text="Расписание кортов на выбранный день",
            style="Title.TLabel",
        ).pack(anchor="w", padx=8, pady=(4, 0))

        self.gantt_panel = GanttPanel(
            self.tab_gantt,
            status_callback=self._set_status,
            on_data_changed=self._on_gantt_data_changed,
        )
        self.gantt_panel.pack(fill=tk.BOTH, expand=True)

    def _on_gantt_data_changed(self) -> None:
        # После изменения из Ганта обновляем списки на других вкладках.
        try:
            self._refresh_booking_combos()
            self._refresh_bookings()
            self._refresh_db_stats()
        except Exception:
            pass

    def _refresh_gantt(self) -> None:
        if hasattr(self, "gantt_panel"):
            self.gantt_panel.reload()

    # --- Общие виджеты: таблица + форма ---

    def _make_crud_panel(
        self,
        parent: ttk.Frame,
        columns: tuple[tuple[str, str, int], ...],
        form_builder,
    ) -> tuple[ttk.Treeview, dict]:
        # columns: (id в tree, заголовок, ширина)
        paned = ttk.Panedwindow(parent, orient=tk.VERTICAL)
        paned.pack(fill=tk.BOTH, expand=True)

        top = ttk.Frame(paned)
        bottom = ttk.Frame(paned, padding=(0, 8, 0, 0))
        paned.add(top, weight=3)
        paned.add(bottom, weight=2)

        col_ids = [c[0] for c in columns]
        tree = ttk.Treeview(top, columns=col_ids, show="headings", height=10)
        for col_id, heading, width in columns:
            tree.heading(col_id, text=heading)
            tree.column(col_id, width=width, anchor=tk.W)

        scroll = ttk.Scrollbar(top, orient=tk.VERTICAL, command=tree.yview)
        tree.configure(yscrollcommand=scroll.set)
        tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scroll.pack(side=tk.RIGHT, fill=tk.Y)

        configure_tree_stripes(tree)
        form_widgets = form_builder(bottom)
        return tree, form_widgets

    # --- Вкладка «Клиенты» ---

    def _build_tab_users(self) -> None:
        ttk.Label(self.tab_users, text="Клиенты клуба", style="Title.TLabel").pack(anchor="w", pady=(0, 4))

        toolbar = ttk.Frame(self.tab_users)
        toolbar.pack(anchor="w", fill=tk.X, pady=(0, 6))
        ttk.Button(toolbar, text="Новый клиент", command=self._new_user).pack(side=tk.LEFT, padx=(0, 6))
        ttk.Button(toolbar, text="Добавить в базу", command=self._add_user).pack(side=tk.LEFT, padx=(0, 6))
        ttk.Button(toolbar, text="Обновить список", command=self._refresh_users).pack(side=tk.LEFT)

        ttk.Label(
            self.tab_users,
            text="Новый клиент: нажмите «Новый клиент», заполните имя, фамилию и email в форме ниже, "
            "затем «Добавить в базу». Для правки существующего — выберите строку в таблице и "
            "«Сохранить изменения».",
            wraplength=900,
        ).pack(anchor="w", pady=(0, 8))

        def build_form(frame: ttk.Frame) -> dict:
            w: dict = {}
            grid = ttk.Frame(frame)
            grid.pack(fill=tk.X)

            labels = [
                ("id", "ID (пусто = новый)"),
                ("first_name", "Имя"),
                ("last_name", "Фамилия"),
                ("email", "Email"),
                ("phone", "Телефон"),
            ]
            for row, (key, label) in enumerate(labels):
                ttk.Label(grid, text=label + ":").grid(row=row, column=0, sticky="w", padx=(0, 8), pady=3)
                entry = ttk.Entry(grid, width=40)
                entry.grid(row=row, column=1, sticky="ew", pady=3)
                w[key] = entry
            w["id"].configure(state="readonly")
            grid.columnconfigure(1, weight=1)

            btns = ttk.Frame(frame)
            btns.pack(fill=tk.X, pady=(12, 0))
            ttk.Button(btns, text="Добавить в базу", command=self._add_user).pack(side=tk.LEFT, padx=(0, 6))
            ttk.Button(btns, text="Сохранить изменения", command=self._update_user).pack(side=tk.LEFT, padx=(0, 6))
            ttk.Button(btns, text="Удалить", command=self._delete_user).pack(side=tk.LEFT, padx=(0, 6))
            ttk.Button(btns, text="Очистить форму", command=self._new_user).pack(side=tk.LEFT)

            return w

        cols = (
            ("id", "ID", 50),
            ("first_name", "Имя", 120),
            ("last_name", "Фамилия", 120),
            ("email", "Email", 180),
            ("phone", "Телефон", 120),
        )
        self.users_tree, self.user_form = self._make_crud_panel(self.tab_users, cols, build_form)
        self.users_tree.bind("<<TreeviewSelect>>", self._on_user_select)
        self._refresh_users()

    def _refresh_users(self) -> None:
        def work() -> None:
            self._reload_users_tree()

        self._run_safe("Загрузка клиентов", work)

    def _on_user_select(self, _event=None) -> None:
        sel = self.users_tree.selection()
        if not sel:
            return
        vals = self.users_tree.item(sel[0], "values")
        self._set_form(self.user_form, {
            "id": vals[0],
            "first_name": vals[1],
            "last_name": vals[2],
            "email": vals[3],
            "phone": vals[4],
        })

    def _clear_user_form(self) -> None:
        self._set_form(self.user_form, {
            "id": "",
            "first_name": "",
            "last_name": "",
            "email": "",
            "phone": "",
        })

    def _new_user(self) -> None:
        self._clear_user_form()
        sel = self.users_tree.selection()
        if sel:
            self.users_tree.selection_remove(sel)
        self.user_form["first_name"].focus_set()

    def _read_user_fields(self) -> tuple[str, str, str, str]:
        first_name = self.user_form["first_name"].get().strip()
        last_name = self.user_form["last_name"].get().strip()
        email = self.user_form["email"].get().strip()
        phone = self.user_form["phone"].get().strip()
        if not first_name or not last_name:
            raise ValueError("Укажите имя и фамилию клиента.")
        if not email:
            raise ValueError("Укажите email клиента.")
        return first_name, last_name, email, phone

    def _reload_users_tree(self) -> None:
        for item in self.users_tree.get_children():
            self.users_tree.delete(item)
        for index, user in enumerate(backend.list_clients()):
            self.users_tree.insert(
                "",
                tk.END,
                iid=str(user.id),
                values=(user.id, user.first_name, user.last_name, user.email, user.phone),
                tags=(stripe_tag_for_index(index),),
            )
        self._refresh_booking_combos()
        self._refresh_gantt()

    def _add_user(self) -> None:
        try:
            first_name, last_name, email, phone = self._read_user_fields()
        except ValueError as exc:
            messagebox.showwarning("Клиенты", str(exc))
            return

        def work() -> None:
            new_user = backend.create_client(first_name, last_name, email, phone)
            self._reload_users_tree()
            self.users_tree.selection_set(str(new_user.id))
            self.users_tree.see(str(new_user.id))
            self._on_user_select()
            messagebox.showinfo("Клиенты", f"Клиент добавлен (id={new_user.id}).")

        self._run_safe("Добавление клиента", work)

    def _update_user(self) -> None:
        user_id = self.user_form["id"].get().strip()
        if not user_id:
            messagebox.showwarning(
                "Клиенты",
                "Выберите клиента в таблице для изменения или создайте нового через «Новый клиент».",
            )
            return

        try:
            first_name, last_name, email, phone = self._read_user_fields()
        except ValueError as exc:
            messagebox.showwarning("Клиенты", str(exc))
            return

        def work() -> None:
            user = backend.User(
                first_name=first_name,
                last_name=last_name,
                email=email,
                phone=phone,
                user_id=int(user_id),
            )
            backend.update_client(user)
            self._refresh_users()
            messagebox.showinfo("Клиенты", "Данные сохранены.")

        self._run_safe("Сохранение клиента", work)

    def _delete_user(self) -> None:
        user_id = self.user_form["id"].get().strip()
        if not user_id:
            messagebox.showwarning("Клиенты", "Выберите клиента для удаления.")
            return
        if not messagebox.askyesno("Удаление", f"Удалить клиента id={user_id}?"):
            return

        def work() -> None:
            backend.delete_client(int(user_id))
            self._clear_user_form()
            self._refresh_users()
            messagebox.showinfo("Клиенты", "Клиент удалён.")

        self._run_safe("Удаление клиента", work)

    # --- Вкладка «Корты» ---

    def _build_tab_courts(self) -> None:
        ttk.Label(self.tab_courts, text="Корты клуба", style="Title.TLabel").pack(anchor="w", pady=(0, 8))

        def build_form(frame: ttk.Frame) -> dict:
            w: dict = {}
            grid = ttk.Frame(frame)
            grid.pack(fill=tk.X)

            for row, (key, label) in enumerate([
                ("id", "ID (пусто = новый)"),
                ("name", "Название"),
                ("description", "Описание"),
            ]):
                ttk.Label(grid, text=label + ":").grid(row=row, column=0, sticky="w", padx=(0, 8), pady=3)
                entry = ttk.Entry(grid, width=40)
                entry.grid(row=row, column=1, sticky="ew", pady=3)
                w[key] = entry
            w["id"].configure(state="readonly")

            w["is_active"] = tk.BooleanVar(value=True)
            ttk.Checkbutton(grid, text="Доступен для бронирования", variable=w["is_active"]).grid(
                row=3, column=1, sticky="w", pady=3
            )
            grid.columnconfigure(1, weight=1)

            btns = ttk.Frame(frame)
            btns.pack(fill=tk.X, pady=(12, 0))
            ttk.Button(btns, text="Обновить список", command=self._refresh_courts).pack(side=tk.LEFT, padx=(0, 6))
            ttk.Button(btns, text="Добавить", command=self._add_court).pack(side=tk.LEFT, padx=(0, 6))
            ttk.Button(btns, text="Сохранить изменения", command=self._update_court).pack(side=tk.LEFT, padx=(0, 6))
            ttk.Button(btns, text="Удалить", command=self._delete_court).pack(side=tk.LEFT, padx=(0, 6))
            ttk.Button(btns, text="Очистить форму", command=self._clear_court_form).pack(side=tk.LEFT)

            return w

        cols = (
            ("id", "ID", 50),
            ("name", "Название", 140),
            ("description", "Описание", 260),
            ("is_active", "Активен", 80),
        )
        self.courts_tree, self.court_form = self._make_crud_panel(self.tab_courts, cols, build_form)
        self.courts_tree.bind("<<TreeviewSelect>>", self._on_court_select)
        self._refresh_courts()

    def _refresh_courts(self) -> None:
        def work() -> None:
            for item in self.courts_tree.get_children():
                self.courts_tree.delete(item)
            for index, court in enumerate(backend.list_courts()):
                active = "Да" if court.is_active else "Нет"
                self.courts_tree.insert(
                    "",
                    tk.END,
                    iid=str(court.id),
                    values=(court.id, court.name, court.description, active),
                    tags=(stripe_tag_for_index(index),),
                )
            self._refresh_booking_combos()
            self._refresh_gantt()

        self._run_safe("Загрузка кортов", work)

    def _on_court_select(self, _event=None) -> None:
        sel = self.courts_tree.selection()
        if not sel:
            return
        vals = self.courts_tree.item(sel[0], "values")
        self.court_form["is_active"].set(vals[3] == "Да")
        self._set_form(self.court_form, {
            "id": vals[0],
            "name": vals[1],
            "description": vals[2],
        })

    def _clear_court_form(self) -> None:
        self.court_form["is_active"].set(True)
        self._set_form(self.court_form, {"id": "", "name": "", "description": ""})

    def _add_court(self) -> None:
        def work() -> None:
            backend.create_court(
                self.court_form["name"].get().strip(),
                self.court_form["description"].get().strip(),
                self.court_form["is_active"].get(),
            )
            self._refresh_courts()
            messagebox.showinfo("Корты", "Корт добавлен.")

        self._run_safe("Добавление корта", work)

    def _update_court(self) -> None:
        court_id = self.court_form["id"].get().strip()
        if not court_id:
            messagebox.showwarning("Корты", "Выберите корт в таблице.")
            return

        def work() -> None:
            court = backend.Court(
                name=self.court_form["name"].get().strip(),
                description=self.court_form["description"].get().strip(),
                is_active=self.court_form["is_active"].get(),
                court_id=int(court_id),
            )
            backend.update_court(court)
            self._refresh_courts()
            messagebox.showinfo("Корты", "Данные сохранены.")

        self._run_safe("Сохранение корта", work)

    def _delete_court(self) -> None:
        court_id = self.court_form["id"].get().strip()
        if not court_id:
            messagebox.showwarning("Корты", "Выберите корт для удаления.")
            return
        if not messagebox.askyesno("Удаление", f"Удалить корт id={court_id}?"):
            return

        def work() -> None:
            backend.delete_court(int(court_id))
            self._clear_court_form()
            self._refresh_courts()
            messagebox.showinfo("Корты", "Корт удалён.")

        self._run_safe("Удаление корта", work)

    # --- Вкладка «Бронирования» ---

    def _build_tab_bookings(self) -> None:
        ttk.Label(self.tab_bookings, text="Бронирования", style="Title.TLabel").pack(anchor="w", pady=(0, 8))

        filter_frame = ttk.LabelFrame(self.tab_bookings, text="Фильтр списка", padding=8)
        filter_frame.pack(fill=tk.X, pady=(0, 8))

        ttk.Label(filter_frame, text="Клиент:").grid(row=0, column=0, sticky="w", padx=(0, 6))
        self.filter_user = ttk.Combobox(filter_frame, width=28, state="readonly")
        self.filter_user.grid(row=0, column=1, sticky="w", padx=(0, 16))

        ttk.Label(filter_frame, text="Корт:").grid(row=0, column=2, sticky="w", padx=(0, 6))
        self.filter_court = ttk.Combobox(filter_frame, width=20, state="readonly")
        self.filter_court.grid(row=0, column=3, sticky="w", padx=(0, 16))

        ttk.Label(filter_frame, text="Дата:").grid(row=0, column=4, sticky="w", padx=(0, 6))
        self.filter_date_picker = create_date_picker(filter_frame)
        self.filter_date_picker.grid(row=0, column=5, sticky="w", padx=(0, 16))
        self._use_date_filter = False

        ttk.Button(filter_frame, text="Применить фильтр", command=self._apply_booking_filter).grid(
            row=0, column=6, padx=(0, 6)
        )
        ttk.Button(filter_frame, text="Сбросить фильтр", command=self._reset_booking_filter).grid(row=0, column=7)

        def build_form(frame: ttk.Frame) -> dict:
            w: dict = {}
            grid = ttk.Frame(frame)
            grid.pack(fill=tk.X)

            ttk.Label(grid, text="ID (пусто = новая бронь):").grid(row=0, column=0, sticky="w", padx=(0, 8), pady=3)
            w["id"] = ttk.Entry(grid, width=10)
            w["id"].grid(row=0, column=1, sticky="w", pady=3)
            w["id"].configure(state="readonly")

            ttk.Label(grid, text="Клиент:").grid(row=1, column=0, sticky="w", padx=(0, 8), pady=3)
            w["user"] = ttk.Combobox(grid, width=36, state="readonly")
            w["user"].grid(row=1, column=1, sticky="ew", pady=3)

            ttk.Label(grid, text="Корт:").grid(row=2, column=0, sticky="w", padx=(0, 8), pady=3)
            w["court"] = ttk.Combobox(grid, width=36, state="readonly")
            w["court"].grid(row=2, column=1, sticky="ew", pady=3)

            ttk.Label(grid, text="Дата:").grid(row=3, column=0, sticky="w", padx=(0, 8), pady=3)
            w["booking_date"] = create_date_picker(grid)
            w["booking_date"].grid(row=3, column=1, sticky="w", pady=3)

            ttk.Label(grid, text=f"Начало (час {Booking.OPEN_HOUR}–{Booking.LAST_START_HOUR}):").grid(
                row=4, column=0, sticky="w", padx=(0, 8), pady=3
            )
            w["start_hour"] = ttk.Spinbox(
                grid,
                from_=Booking.OPEN_HOUR,
                to=Booking.LAST_START_HOUR,
                width=6,
            )
            w["start_hour"].grid(row=4, column=1, sticky="w", pady=3)
            w["start_hour"].set(Booking.OPEN_HOUR)

            ttk.Label(grid, text="Длительность (часов):").grid(row=5, column=0, sticky="w", padx=(0, 8), pady=3)
            w["duration_hours"] = ttk.Spinbox(grid, from_=1, to=Booking.CLOSE_HOUR - Booking.OPEN_HOUR, width=6)
            w["duration_hours"].grid(row=5, column=1, sticky="w", pady=3)
            w["duration_hours"].set(1)

            ttk.Label(
                grid,
                text="Один клиент может занять несколько кортов в одно время. "
                "Один корт — без пересечений по времени.",
                wraplength=420,
            ).grid(row=6, column=0, columnspan=2, sticky="w", pady=(6, 0))

            grid.columnconfigure(1, weight=1)

            btns = ttk.Frame(frame)
            btns.pack(fill=tk.X, pady=(12, 0))
            ttk.Button(btns, text="Обновить список", command=self._refresh_bookings).pack(side=tk.LEFT, padx=(0, 6))
            ttk.Button(btns, text="Создать бронь", command=self._add_booking).pack(side=tk.LEFT, padx=(0, 6))
            ttk.Button(btns, text="Сохранить изменения", command=self._update_booking).pack(side=tk.LEFT, padx=(0, 6))
            ttk.Button(btns, text="Удалить", command=self._delete_booking).pack(side=tk.LEFT, padx=(0, 6))
            ttk.Button(btns, text="Очистить форму", command=self._clear_booking_form).pack(side=tk.LEFT)

            return w

        cols = (
            ("id", "ID", 45),
            ("client", "Клиент", 140),
            ("court", "Корт", 90),
            ("booking_date", "Дата", 95),
            ("time_range", "Время", 110),
            ("duration_hours", "Часов", 55),
        )
        paned = ttk.Panedwindow(self.tab_bookings, orient=tk.VERTICAL)
        paned.pack(fill=tk.BOTH, expand=True)
        top = ttk.Frame(paned)
        bottom = ttk.Frame(paned, padding=(0, 8, 0, 0))
        paned.add(top, weight=3)
        paned.add(bottom, weight=2)

        col_ids = [c[0] for c in cols]
        self.bookings_tree = ttk.Treeview(top, columns=col_ids, show="headings", height=8)
        for col_id, heading, width in cols:
            self.bookings_tree.heading(col_id, text=heading)
            self.bookings_tree.column(col_id, width=width, anchor=tk.W)
        scroll = ttk.Scrollbar(top, orient=tk.VERTICAL, command=self.bookings_tree.yview)
        self.bookings_tree.configure(yscrollcommand=scroll.set)
        self.bookings_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scroll.pack(side=tk.RIGHT, fill=tk.Y)

        configure_tree_stripes(self.bookings_tree)
        self.booking_form = build_form(bottom)
        self.bookings_tree.bind("<<TreeviewSelect>>", self._on_booking_select)

        self._user_display_map: dict[str, int] = {}
        self._court_display_map: dict[str, int] = {}
        self._refresh_booking_combos()
        self._refresh_bookings()

    def _refresh_booking_combos(self) -> None:
        try:
            users = backend.list_clients()
            courts = backend.list_courts()

            self._user_display_map = {
                f"{u.id}: {u.first_name} {u.last_name}": u.id for u in users
            }
            self._court_display_map = {
                court_combo_label(c.id, c.name, c.description or ""): c.id for c in courts
            }

            user_values = ["— все —"] + list(self._user_display_map.keys())
            court_values = ["— все —"] + list(self._court_display_map.keys())

            self.filter_user["values"] = user_values
            self.filter_court["values"] = court_values
            if not self.filter_user.get():
                self.filter_user.set("— все —")
            if not self.filter_court.get():
                self.filter_court.set("— все —")

            form_users = list(self._user_display_map.keys())
            form_courts = list(self._court_display_map.keys())
            self.booking_form["user"]["values"] = form_users
            self.booking_form["court"]["values"] = form_courts
        except Exception:
            pass

    def _reset_booking_filter(self) -> None:
        self.filter_user.set("— все —")
        self.filter_court.set("— все —")
        self._use_date_filter = False
        self._refresh_bookings()

    def _refresh_bookings(self) -> None:
        def work() -> None:
            users = {u.id: f"{u.first_name} {u.last_name}" for u in backend.list_clients()}
            courts = {c.id: c.name for c in backend.list_courts()}

            user_id = None
            court_id = None
            booking_date = None

            fu = self.filter_user.get()
            if fu and fu != "— все —":
                user_id = self._user_display_map.get(fu)

            fc = self.filter_court.get()
            if fc and fc != "— все —":
                court_id = self._court_display_map.get(fc)

            if self._use_date_filter:
                booking_date = get_date_picker_value(self.filter_date_picker)

            for item in self.bookings_tree.get_children():
                self.bookings_tree.delete(item)

            for index, b in enumerate(
                backend.list_bookings(user_id=user_id, court_id=court_id, booking_date=booking_date)
            ):
                client_name = users.get(b.user_id, f"id={b.user_id}")
                court_name = courts.get(b.court_id, f"id={b.court_id}")
                time_range = f"{b.start_hour}:00–{b.end_hour}:00"
                self.bookings_tree.insert(
                    "",
                    tk.END,
                    iid=str(b.id),
                    values=(
                        b.id,
                        client_name,
                        court_name,
                        format_display_date_value(b.booking_date),
                        time_range,
                        b.duration_hours,
                    ),
                    tags=(stripe_tag_for_index(index),),
                )

        self._run_safe("Загрузка бронирований", work)

    def _apply_booking_filter(self) -> None:
        self._use_date_filter = True
        self._refresh_bookings()

    def _on_booking_select(self, _event=None) -> None:
        sel = self.bookings_tree.selection()
        if not sel:
            return
        booking_id = int(sel[0])
        booking = backend.get_booking(booking_id)
        if not booking:
            return

        user_key = next((k for k, v in self._user_display_map.items() if v == booking.user_id), "")
        court_key = next((k for k, v in self._court_display_map.items() if v == booking.court_id), "")

        self._set_form(self.booking_form, {"id": str(booking.id)})
        self.booking_form["user"].set(user_key)
        self.booking_form["court"].set(court_key)
        set_date_picker_value(self.booking_form["booking_date"], booking.booking_date)
        self.booking_form["start_hour"].set(booking.start_hour)
        self.booking_form["duration_hours"].set(booking.duration_hours)

    def _clear_booking_form(self) -> None:
        self._set_form(self.booking_form, {"id": ""})
        self.booking_form["user"].set("")
        self.booking_form["court"].set("")
        set_date_picker_value(self.booking_form["booking_date"], date.today())
        self.booking_form["start_hour"].set(Booking.OPEN_HOUR)
        self.booking_form["duration_hours"].set(1)

    def _read_booking_from_form(self) -> backend.Booking:
        user_key = self.booking_form["user"].get()
        court_key = self.booking_form["court"].get()
        if not user_key or not court_key:
            raise ValueError("Выберите клиента и корт")

        booking_id = self.booking_form["id"].get().strip()
        return backend.Booking(
            user_id=self._user_display_map[user_key],
            court_id=self._court_display_map[court_key],
            booking_date=get_date_picker_value(self.booking_form["booking_date"]),
            start_hour=int(self.booking_form["start_hour"].get()),
            duration_hours=int(self.booking_form["duration_hours"].get()),
            booking_id=int(booking_id) if booking_id else None,
        )

    def _add_booking(self) -> None:
        def work() -> None:
            b = self._read_booking_from_form()
            backend.create_booking(
                b.user_id,
                b.court_id,
                b.booking_date,
                b.start_hour,
                b.duration_hours,
            )
            self._refresh_bookings()
            self._refresh_gantt()
            self._refresh_db_stats()
            messagebox.showinfo("Бронирования", "Бронь создана.")

        self._run_safe("Создание брони", work)

    def _update_booking(self) -> None:
        if not self.booking_form["id"].get().strip():
            messagebox.showwarning("Бронирования", "Выберите бронь в таблице.")
            return

        def work() -> None:
            booking = self._read_booking_from_form()
            backend.update_booking(booking)
            self._refresh_bookings()
            self._refresh_gantt()
            messagebox.showinfo("Бронирования", "Бронь обновлена.")

        self._run_safe("Сохранение брони", work)

    def _delete_booking(self) -> None:
        booking_id = self.booking_form["id"].get().strip()
        if not booking_id:
            messagebox.showwarning("Бронирования", "Выберите бронь для удаления.")
            return
        if not messagebox.askyesno("Удаление", f"Удалить бронь id={booking_id}?"):
            return

        def work() -> None:
            backend.delete_booking(int(booking_id))
            self._clear_booking_form()
            self._refresh_bookings()
            self._refresh_gantt()
            self._refresh_db_stats()
            messagebox.showinfo("Бронирования", "Бронь удалена.")

        self._run_safe("Удаление брони", work)

    # --- Вспомогательные методы ---

    def _set_form(self, form: dict, values: dict) -> None:
        for key, value in values.items():
            widget = form.get(key)
            if widget is None:
                continue
            if isinstance(widget, ttk.Entry):
                was_readonly = str(widget.cget("state")) == "readonly"
                if was_readonly:
                    widget.configure(state="normal")
                widget.delete(0, tk.END)
                widget.insert(0, str(value))
                if was_readonly:
                    widget.configure(state="readonly")

def main() -> None:
    app = BookingApp()
    app.mainloop()


if __name__ == "__main__":
    main()
