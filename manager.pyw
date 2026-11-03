import ctypes
import ipaddress
import json
import os
from pathlib import Path
import queue
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from urllib.parse import urlsplit

import app_routing

APP_DIR = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent
DATA_DIR = Path(os.environ.get("LOCALAPPDATA", APP_DIR)) / "DirectLane"
STATE_PATH = DATA_DIR / "domains.json"
BRIDGE = Path(getattr(sys, "_MEIPASS", APP_DIR)) / "routes.ps1"
CATALOG_PATH = Path(getattr(sys, "_MEIPASS", APP_DIR)) / "catalog.json"
ICON_PATH = Path(getattr(sys, "_MEIPASS", APP_DIR)) / "assets" / "directlane.ico"
METRIC = 42
LANG = "en"
RU = {
    "Enter a website address.": "Введите адрес сайта.",
    "Enter a domain such as example.com or https://example.com/.": "Нужен адрес вида example.ru или https://example.ru/.",
    "Enter a domain without a login or port number.": "Укажите домен без логина и номера порта.",
    "Invalid domain name.": "Некорректное имя домена.",
    "DNS returned no IPv4 address for {host}.": "DNS не вернул IPv4-адрес для {host}.",
    "No public IPv4 address for {host}.": "Для {host} нет публичных IPv4-адресов.",
    "Could not change the route.": "Не удалось изменить маршрут.",
    "domains.json has an unknown format.": "Файл domains.json имеет неизвестный формат.",
    "A competing route exists for one of these IPs. Nothing changed.": "Есть конкурирующий маршрут к одному из адресов. Правила не изменены.",
    "{domain}: {count} IPs found; {added} routes added.": "{domain}: найдено {count} IP; новых маршрутов: {added}.",
    "The domain is no longer in the list.": "Домен уже удалён из списка.",
    "{domain} removed. Unused routes removed.": "{domain} удалён. Неиспользуемые маршруты удалены.",
    "Previous routes removed.": "Прежние правила удалены.",
    "Removal did not finish.": "Удаление не завершилось.",
    "Domains outside VPN": "Домены без VPN",
    "Enter a website. Its IPs will use your regular connection.": "Введите адрес сайта. Его IP будут открываться через обычный интернет.",
    "Add": "Добавить",
    "My domains": "Мои домены",
    "Popular sites": "Частые сайты",
    "Existing routes": "Другие маршруты",
    "Domain / addresses": "Домен / адреса",
    "Status": "Состояние",
    "Refresh selected IPs": "Обновить IP выбранного",
    "Remove selected": "Удалить выбранный",
    "Refresh view": "Обновить экран",
    "Choose a site and press Add. DNS addresses are checked when you add it.": "Выберите сайт и нажмите «Добавить». IP проверяются при добавлении.",
    "Search sites": "Поиск сайтов",
    "Site": "Сайт",
    "Domain": "Домен",
    "+ Add selected site": "+ Добавить выбранный сайт",
    "These routes were created outside DirectLane and are shown for reference.": "Эти маршруты добавлены вне DirectLane и показаны для справки.",
    "Network": "Сеть",
    "Gateway": "Шлюз",
    "Loading...": "Загрузка...",
    "Checking addresses and routes...": "Проверяю адреса и маршруты...",
    "Error: {error}": "Ошибка: {error}",
    "Could not complete the action": "Не удалось выполнить действие",
    "Bypass active": "В обход VPN",
    "Check: {good}/{total} IPs": "Проверить: {good}/{total} IP",
    "Regular connection: {name} · {gateway}": "Обычный интернет: {name} · {gateway}",
    "IPs can change. If the website stops working, select Refresh selected IPs.": "IP могут меняться. Если сайт перестал работать, нажмите «Обновить IP выбранного».",
    "Select a domain to see its addresses.": "Выберите домен, чтобы увидеть его адреса.",
    "Website address": "Адрес сайта",
    "Could not open the app": "Не удалось открыть программу",
    "Applications": "Приложения",
    "Installed program (.exe)": "Установленная программа (.exe)",
    "Select program": "Выбрать программу",
    "Running programs": "Запущенные программы",
    "Find a running program": "Поиск запущенной программы",
    "Show background processes": "Показать фоновые процессы",
    "Processes": "Процессы",
    "Window": "Окно",
    "Choose selected": "Выбрать отмеченную",
    "Browse .exe": "Обзор .exe",
    "Refresh list": "Обновить список",
    "Finding running programs...": "Ищу запущенные программы...",
    "Could not list running programs.": "Не удалось получить список запущенных программ.",
    "Remove program": "Удалить программу",
    "Apply app rules": "Применить правила приложений",
    "Program": "Программа",
    "Executable path": "Путь к программе",
    "Saved": "Сохранено",
    "Select an installed program. Its traffic will use the regular adapter.": "Выберите установленную программу. Её трафик пойдёт через обычный адаптер.",
    "Keep DirectLane open. VPN Kill Switch can block direct traffic; DNS may still use the VPN.": "Оставьте DirectLane открытым. Kill Switch VPN может блокировать прямой трафик; DNS может оставаться внутри VPN.",
    "Rule saved for {name}. Check its external IP.": "Правило для {name} сохранено. Проверьте его внешний IP.",
    "Rule removed for {name}.": "Правило для {name} удалено.",
    "Rules applied. Keep DirectLane open and check the program's external IP.": "Правила применены. Оставьте DirectLane открытым и проверьте внешний IP программы.",
    "Select an existing .exe file.": "Выберите существующий файл .exe.",
    "Routing engine settings have an unknown format.": "Неизвестный формат настроек сетевого компонента.",
    "Another routing engine instance is running. Close it before applying rules.": "Запущен другой экземпляр сетевого компонента. Закройте его перед применением правил.",
    "DirectLane is already running.": "DirectLane уже запущен.",
}


def tr(message, **kwargs):
    return (RU.get(message, message) if LANG == "ru" else message).format(**kwargs)


def paste_on_any_layout(event):
    """Handle the physical V key when a non-Latin keyboard layout is active."""
    if event.keycode == 86 and event.state & 0x4:
        event.widget.event_generate("<<Paste>>")
        return "break"


def load_catalog():
    entries = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
    return {item["domain"]: item for item in entries}


def catalog_matches(item, query):
    query = query.strip().casefold()
    return not query or any(query in str(item[key]).casefold() for key in ("domain", "name_en", "name_ru"))


def normalize_domain(value):
    value = value.strip()
    if not value:
        raise ValueError(tr("Enter a website address."))
    if "://" not in value:
        value = "https://" + value
    parsed = urlsplit(value)
    if parsed.scheme not in {"https", "http"} or not parsed.hostname:
        raise ValueError(tr("Enter a domain such as example.com or https://example.com/."))
    if parsed.username or parsed.password or parsed.port:
        raise ValueError(tr("Enter a domain without a login or port number."))
    try:
        domain = parsed.hostname.rstrip(".").encode("idna").decode("ascii").lower()
    except UnicodeError as exc:
        raise ValueError(tr("Invalid domain name.")) from exc
    if len(domain) > 253 or not all(
        0 < len(part) <= 63 and re.fullmatch(r"[a-z0-9](?:[a-z0-9-]*[a-z0-9])?", part)
        for part in domain.split(".")
    ) or "." not in domain:
        raise ValueError(tr("Invalid domain name."))
    return domain


def resolve_domain(domain, extra_hosts=()):
    hosts = [domain]
    if len(domain.split(".")) == 2 and not domain.startswith("www."):
        hosts.append("www." + domain)
    hosts.extend(extra_hosts)
    hosts = list(dict.fromkeys(hosts))
    found = {}
    for host in hosts:
        try:
            answers = socket.getaddrinfo(host, 443, socket.AF_INET, socket.SOCK_STREAM)
        except socket.gaierror:
            if host == domain:
                raise RuntimeError(tr("DNS returned no IPv4 address for {host}.", host=host))
            continue
        ips = sorted({answer[4][0] for answer in answers}, key=lambda ip: int(ipaddress.IPv4Address(ip)))
        ips = [ip for ip in ips if ipaddress.IPv4Address(ip).is_global]
        if host == domain and not ips:
            raise RuntimeError(tr("No public IPv4 address for {host}.", host=host))
        if ips:
            found[host] = ips
    return found


def run_bridge(action, **kwargs):
    args = ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
            "-File", str(BRIDGE), "-Action", action]
    for key, value in kwargs.items():
        args.extend(["-" + key, str(value)])
    result = subprocess.run(args, capture_output=True, text=True, errors="replace", timeout=35,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if result.returncode:
        raise RuntimeError((result.stderr or result.stdout or tr("Could not change the route.")).strip())
    if action == "Snapshot":
        return json.loads(result.stdout)
    return result.stdout.strip()


def load_state():
    if not STATE_PATH.exists():
        return {"version": 1, "domains": {}, "routes": {}}
    state = json.loads(STATE_PATH.read_text(encoding="utf-8-sig"))
    if state.get("version") != 1 or not isinstance(state.get("domains"), dict) or not isinstance(state.get("routes"), dict):
        raise RuntimeError(tr("domains.json has an unknown format."))
    return state


def save_state(state):
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix="domains-", suffix=".tmp", dir=DATA_DIR)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as file:
            json.dump(state, file, ensure_ascii=False, indent=2)
            file.flush()
            os.fsync(file.fileno())
        os.replace(name, STATE_PATH)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def direct_cover(ip, snapshot):
    target = ipaddress.IPv4Address(ip)
    matches = []
    for route in snapshot["routes"]:
        try:
            network = ipaddress.IPv4Network(route["prefix"], strict=False)
        except ValueError:
            continue
        if network.prefixlen > 0 and target in network:
            matches.append((network.prefixlen, route))
    if not matches:
        return None
    best_len = max(length for length, _ in matches)
    best = [route for length, route in matches if length == best_len]
    direct = [route for route in best if route["interface_index"] == snapshot["interface_index"]
              and route["gateway"] == snapshot["gateway"]]
    if direct and len(direct) == len(best):
        return "direct"
    if direct:
        return "conflict"
    return None


def owned_route_present(ip, details, snapshot):
    return any(route["prefix"] == ip + "/32" and route["gateway"] == details["gateway"]
               and route["metric"] == METRIC and route["interface_index"] == snapshot["interface_index"]
               and snapshot["interface_guid"] == details["interface_guid"]
               for route in snapshot["routes"])


def flatten_ips(hosts):
    return sorted({ip for values in hosts.values() for ip in values}, key=lambda ip: int(ipaddress.IPv4Address(ip)))


def cleanup_orphans(state):
    needed = {ip for record in state["domains"].values() for ip in record["ips"]}
    for ip, details in list(state["routes"].items()):
        if ip in needed:
            continue
        run_bridge("Remove", Prefix=ip + "/32", Gateway=details["gateway"],
                   InterfaceGuid=details["interface_guid"], Metric=METRIC)
        state["routes"].pop(ip)
        save_state(state)


def add_or_refresh(domain):
    state = load_state()
    catalog = load_catalog()
    extras = catalog.get(domain, {}).get("hosts", ())
    hosts = resolve_domain(domain, extras)
    ips = flatten_ips(hosts)
    snapshot = run_bridge("Snapshot")
    if any(direct_cover(ip, snapshot) == "conflict" for ip in ips):
        raise RuntimeError(tr("A competing route exists for one of these IPs. Nothing changed."))
    state["domains"][domain] = {"hosts": hosts, "ips": ips}
    save_state(state)
    added = 0
    for ip in ips:
        if direct_cover(ip, snapshot) == "direct":
            continue
        if ip in state["routes"] and owned_route_present(ip, state["routes"][ip], snapshot):
            continue
        details = {"gateway": snapshot["gateway"], "interface_guid": snapshot["interface_guid"]}
        state["routes"][ip] = details
        save_state(state)
        try:
            run_bridge("Add", Prefix=ip + "/32", Gateway=details["gateway"],
                       InterfaceIndex=snapshot["interface_index"], InterfaceGuid=details["interface_guid"], Metric=METRIC)
            added += 1
            snapshot["routes"].append({"prefix": ip + "/32", "gateway": details["gateway"],
                                       "interface_index": snapshot["interface_index"], "metric": METRIC})
        except Exception:
            # Keep the recorded intent so a later refresh or deletion can reconcile an interrupted change.
            raise
    cleanup_orphans(state)
    return tr("{domain}: {count} IPs found; {added} routes added.", domain=domain, count=len(ips), added=added)


def delete_domain(domain):
    state = load_state()
    if domain not in state["domains"]:
        raise RuntimeError(tr("The domain is no longer in the list."))
    del state["domains"][domain]
    save_state(state)
    cleanup_orphans(state)
    return tr("{domain} removed. Unused routes removed.", domain=domain)


class Window:
    def __init__(self, root):
        global LANG
        LANG = load_state().get("language", "en")
        self.root = root
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self.root.geometry("860x600")
        self.root.minsize(670, 470)
        self.events = queue.Queue()
        self.busy = False
        self.snapshot = None
        self.catalog = load_catalog()
        self.build()
        self.set_language(LANG, persist=False)
        self.root.after(100, self.poll)
        self.reload()

    def build(self):
        outer = ttk.Frame(self.root, padding=16)
        outer.pack(fill="both", expand=True)
        header = ttk.Frame(outer)
        header.pack(fill="x")
        self.heading = ttk.Label(header, font=("Segoe UI", 17, "bold"))
        self.heading.pack(side="left")
        self.language_value = tk.StringVar(value="English")
        language = ttk.Combobox(header, textvariable=self.language_value, values=("English", "Русский"),
                                state="readonly", width=11)
        language.pack(side="right")
        language.bind("<<ComboboxSelected>>", lambda _: self.set_language("ru" if self.language_value.get() == "Русский" else "en"))
        self.subtitle = ttk.Label(outer)
        self.subtitle.pack(anchor="w", pady=(2, 12))
        row = ttk.Frame(outer)
        row.pack(fill="x")
        self.domain_value = tk.StringVar()
        entry = ttk.Entry(row, textvariable=self.domain_value)
        entry.pack(side="left", fill="x", expand=True)
        entry.bind("<Return>", lambda _: self.add())
        entry.bind("<Control-KeyPress>", paste_on_any_layout)
        self.add_button = ttk.Button(row, command=self.add)
        self.add_button.pack(side="left", padx=(8, 0))
        tabs = ttk.Notebook(outer)
        tabs.pack(fill="both", expand=True, pady=(14, 0))
        main = ttk.Frame(tabs, padding=10)
        popular = ttk.Frame(tabs, padding=10)
        programs = ttk.Frame(tabs, padding=10)
        old = ttk.Frame(tabs, padding=10)
        tabs.add(main)
        tabs.add(popular)
        tabs.add(programs)
        tabs.add(old)
        self.tabs = tabs
        self.domains = ttk.Treeview(main, columns=("ips", "status"), show="headings", height=8)
        self.domains.column("ips", width=420)
        self.domains.column("status", width=260)
        self.domains.pack(fill="both", expand=True)
        self.domains.bind("<<TreeviewSelect>>", lambda _: self.show_details())
        actions = ttk.Frame(main)
        actions.pack(fill="x", pady=(8, 4))
        self.update_button = ttk.Button(actions, command=self.update)
        self.update_button.pack(side="left")
        self.delete_button = ttk.Button(actions, command=self.delete)
        self.delete_button.pack(side="left", padx=8)
        self.reload_button = ttk.Button(actions, command=self.reload)
        self.reload_button.pack(side="right")
        self.details = tk.Text(main, height=5, wrap="word", relief="flat", background="#f4f6f8")
        self.details.pack(fill="x", pady=(4, 0))
        self.details.configure(state="disabled")
        self.catalog_intro = ttk.Label(popular)
        self.catalog_intro.pack(anchor="w", pady=(0, 8))
        self.catalog_search_label = ttk.Label(popular)
        self.catalog_search_label.pack(anchor="w")
        self.catalog_search_value = tk.StringVar()
        self.catalog_search_value.trace_add("write", lambda *_: self.render_catalog())
        catalog_entry = ttk.Entry(popular, textvariable=self.catalog_search_value)
        catalog_entry.pack(fill="x", pady=(3, 8))
        catalog_entry.bind("<Control-KeyPress>", paste_on_any_layout)
        self.catalog_tree = ttk.Treeview(popular, columns=("site", "domain"), show="headings")
        self.catalog_tree.column("site", width=300)
        self.catalog_tree.column("domain", width=320)
        self.catalog_tree.pack(fill="both", expand=True)
        self.catalog_tree.bind("<Double-1>", lambda _: self.add_from_catalog())
        self.catalog_button = ttk.Button(popular, command=self.add_from_catalog)
        self.catalog_button.pack(anchor="w", pady=(8, 0))
        self.apps_intro = ttk.Label(programs, wraplength=750)
        self.apps_intro.pack(anchor="w", pady=(0, 8))
        self.apps_tree = ttk.Treeview(programs, columns=("name", "path"), show="headings")
        self.apps_tree.column("name", width=170)
        self.apps_tree.column("path", width=550)
        self.apps_tree.pack(fill="both", expand=True)
        app_actions = ttk.Frame(programs)
        app_actions.pack(fill="x", pady=(8, 4))
        self.app_add_button = ttk.Button(app_actions, command=self.choose_app)
        self.app_add_button.pack(side="left")
        self.app_remove_button = ttk.Button(app_actions, command=self.remove_app)
        self.app_remove_button.pack(side="left", padx=8)
        self.app_apply_button = ttk.Button(app_actions, command=self.apply_app_rules)
        self.app_apply_button.pack(side="right")
        self.apps_note = ttk.Label(programs, wraplength=750)
        self.apps_note.pack(anchor="w", pady=(5, 0))
        self.old_intro = ttk.Label(old)
        self.old_intro.pack(anchor="w", pady=(0, 8))
        self.existing_tree = ttk.Treeview(old, columns=("network", "gateway"), show="headings")
        self.existing_tree.column("network", width=330)
        self.existing_tree.column("gateway", width=290)
        self.existing_tree.pack(fill="both", expand=True)
        self.status = tk.StringVar()
        ttk.Label(outer, textvariable=self.status).pack(anchor="w", pady=(10, 0))

    def set_language(self, value, persist=True):
        global LANG
        LANG = value
        self.language_value.set("Русский" if LANG == "ru" else "English")
        self.root.title("DirectLane — " + tr("Domains outside VPN"))
        self.heading.configure(text="DirectLane")
        self.subtitle.configure(text=tr("Enter a website. Its IPs will use your regular connection."))
        self.add_button.configure(text=tr("Add"))
        self.tabs.tab(0, text=tr("My domains"))
        self.tabs.tab(1, text=tr("Popular sites"))
        self.tabs.tab(2, text=tr("Applications"))
        self.tabs.tab(3, text=tr("Existing routes"))
        self.domains.heading("ips", text=tr("Domain / addresses"))
        self.domains.heading("status", text=tr("Status"))
        self.update_button.configure(text=tr("Refresh selected IPs"))
        self.delete_button.configure(text=tr("Remove selected"))
        self.reload_button.configure(text=tr("Refresh view"))
        self.catalog_intro.configure(text=tr("Choose a site and press Add. DNS addresses are checked when you add it."))
        self.catalog_search_label.configure(text=tr("Search sites"))
        self.catalog_tree.heading("site", text=tr("Site"))
        self.catalog_tree.heading("domain", text=tr("Domain"))
        self.catalog_button.configure(text=tr("+ Add selected site"))
        self.render_catalog()
        self.apps_intro.configure(text=tr("Select an installed program. Its traffic will use the regular adapter."))
        self.apps_tree.heading("name", text=tr("Program"))
        self.apps_tree.heading("path", text=tr("Executable path"))
        self.app_add_button.configure(text=tr("Select program"))
        self.app_remove_button.configure(text=tr("Remove program"))
        self.app_apply_button.configure(text=tr("Apply app rules"))
        self.apps_note.configure(text=tr("Keep DirectLane open. VPN Kill Switch can block direct traffic; DNS may still use the VPN."))
        self.render_apps(load_state())
        self.old_intro.configure(text=tr("These routes were created outside DirectLane and are shown for reference."))
        self.existing_tree.heading("network", text=tr("Network"))
        self.existing_tree.heading("gateway", text=tr("Gateway"))
        self.status.set(tr("Loading..."))
        if persist:
            state = load_state()
            state["language"] = LANG
            save_state(state)
            if self.snapshot:
                self.render(state, self.snapshot)

    def render_catalog(self):
        selected = self.catalog_tree.selection()
        query = self.catalog_search_value.get()
        self.catalog_tree.delete(*self.catalog_tree.get_children())
        for domain, item in self.catalog.items():
            if catalog_matches(item, query):
                self.catalog_tree.insert("", "end", iid=domain,
                                         values=(item["name_ru"] if LANG == "ru" else item["name_en"], domain))
        if selected and self.catalog_tree.exists(selected[0]):
            self.catalog_tree.selection_set(selected[0])

    def start(self, operation, done, status=None):
        if self.busy:
            return
        self.busy = True
        self.status.set(tr(status or "Checking addresses and routes..."))
        for button in self.buttons():
            button.configure(state="disabled")

        def worker():
            try:
                self.events.put((done, operation(), None))
            except Exception as exc:
                self.events.put((done, None, str(exc)))
        threading.Thread(target=worker, daemon=True).start()

    def poll(self):
        try:
            while True:
                done, value, error = self.events.get_nowait()
                self.busy = False
                for button in self.buttons():
                    button.configure(state="normal")
                if error:
                    self.status.set(tr("Error: {error}", error=error.splitlines()[-1]))
                    messagebox.showerror(tr("Could not complete the action"), error)
                else:
                    done(value)
        except queue.Empty:
            pass
        self.root.after(100, self.poll)

    def reload(self, notice=""):
        def work():
            state, snapshot = load_state(), run_bridge("Snapshot")
            app_routing.sync_rules(state, snapshot)
            return state, snapshot
        self.start(work, lambda value: self.render(*value, notice=notice))

    def close(self):
        app_routing.ROUTER.stop()
        self.root.destroy()

    def buttons(self):
        return (self.add_button, self.update_button, self.delete_button, self.reload_button,
                self.catalog_button, self.app_add_button, self.app_remove_button,
                self.app_apply_button)

    def render_apps(self, state):
        selected = self.apps_tree.selection()
        self.apps_tree.delete(*self.apps_tree.get_children())
        for path in sorted(state.get("apps", {}), key=str.casefold):
            self.apps_tree.insert("", "end", iid=path, values=(Path(path).name, path))
        if selected and self.apps_tree.exists(selected[0]):
            self.apps_tree.selection_set(selected[0])

    def choose_app(self):
        self.start(app_routing.list_running_programs, self.show_running_picker,
                   status="Finding running programs...")

    def show_running_picker(self, rows):
        picker = tk.Toplevel(self.root)
        picker.title(tr("Running programs"))
        picker.geometry("1000x560")
        picker.minsize(720, 420)
        picker.transient(self.root)
        picker.grab_set()
        body = ttk.Frame(picker, padding=12)
        body.pack(fill="both", expand=True)
        ttk.Label(body, text=tr("Find a running program")).pack(anchor="w")
        search = tk.StringVar(master=picker)
        search_entry = ttk.Entry(body, textvariable=search)
        search_entry.pack(fill="x", pady=(4, 8))
        search_entry.bind("<Control-KeyPress>", paste_on_any_layout)
        show_background = tk.BooleanVar(master=picker, value=False)
        ttk.Checkbutton(body, text=tr("Show background processes"), variable=show_background).pack(anchor="w", pady=(0, 8))
        table_frame = ttk.Frame(body)
        table_frame.pack(fill="both", expand=True)
        tree = ttk.Treeview(table_frame, columns=("name", "count", "title", "path"), show="headings")
        for column, heading, width in (("name", "Program", 180), ("count", "Processes", 80),
                                       ("title", "Window", 270), ("path", "Executable path", 430)):
            tree.heading(column, text=tr(heading))
            tree.column(column, width=width, minwidth=60)
        tree.pack(side="left", fill="both", expand=True)
        scrollbar = ttk.Scrollbar(table_frame, orient="vertical", command=tree.yview)
        scrollbar.pack(side="right", fill="y")
        tree.configure(yscrollcommand=scrollbar.set)

        def render_rows(*_):
            selected = tree.selection()
            selected_path = rows[int(selected[0])]["path"] if selected and int(selected[0]) < len(rows) else None
            tree.delete(*tree.get_children())
            query = search.get().strip().casefold()
            for index, item in enumerate(rows):
                if not show_background.get() and not item["title"]:
                    continue
                if query and not any(query in str(item[key]).casefold() for key in ("name", "title", "path")):
                    continue
                tree.insert("", "end", iid=str(index),
                            values=(item["name"], len(item["pids"]), item["title"], item["path"]))
                if item["path"] == selected_path:
                    tree.selection_set(str(index))

        search.trace_add("write", render_rows)
        show_background.trace_add("write", render_rows)
        render_rows()

        def add_path(path):
            picker.destroy()
            self.start(lambda: self._change_app(path, remove=False),
                       lambda notice: self.reload(notice))

        def choose_selected(*_):
            selected = tree.selection()
            if selected:
                add_path(rows[int(selected[0])]["path"])

        def browse():
            path = filedialog.askopenfilename(parent=picker, title=tr("Installed program (.exe)"),
                                              initialdir=os.environ.get("ProgramFiles", "C:\\Program Files"),
                                              filetypes=[("EXE", "*.exe")])
            if path:
                add_path(path)

        def refresh():
            nonlocal rows
            try:
                tree.selection_remove(*tree.selection())
                rows = app_routing.list_running_programs()
                render_rows()
            except Exception as exc:
                messagebox.showerror(tr("Could not complete the action"), str(exc), parent=picker)

        actions = ttk.Frame(body)
        actions.pack(fill="x", pady=(10, 0))
        ttk.Button(actions, text=tr("Browse .exe"), command=browse).pack(side="left")
        ttk.Button(actions, text=tr("Refresh list"), command=refresh).pack(side="left", padx=8)
        ttk.Button(actions, text=tr("Choose selected"), command=choose_selected).pack(side="right")
        tree.bind("<Double-1>", choose_selected)
        picker.bind("<Return>", choose_selected)
        search_entry.focus_set()

    def remove_app(self):
        selected = self.apps_tree.selection()
        if selected:
            self.start(lambda: self._change_app(selected[0], remove=True),
                       lambda notice: self.reload(notice))

    def _change_app(self, path, remove):
        state = load_state()
        if remove:
            app_routing.remove_app(state, path)
        else:
            app_routing.add_app(state, path)
        save_state(state)
        app_routing.sync_rules(state, run_bridge("Snapshot"))
        message = "Rule removed for {name}." if remove else "Rule saved for {name}. Check its external IP."
        return tr(message, name=Path(path).name)

    def apply_app_rules(self):
        self.start(lambda: app_routing.sync_rules(load_state(), run_bridge("Snapshot"), reconnect=True),
                   lambda _: self.reload(tr("Rules applied. Keep DirectLane open and check the program's external IP.")))

    def render(self, state, snapshot, notice=""):
        selected = self.selected_domain()
        self.snapshot = snapshot
        self.domains.delete(*self.domains.get_children())
        for domain, record in sorted(state["domains"].items()):
            ips = record["ips"]
            good = sum(direct_cover(ip, snapshot) == "direct" for ip in ips)
            status = tr("Bypass active") if good == len(ips) else tr("Check: {good}/{total} IPs", good=good, total=len(ips))
            self.domains.insert("", "end", iid=domain, values=(f"{domain} · {len(ips)} IP", status))
        if selected in self.domains.get_children():
            self.domains.selection_set(selected)
        self.show_details()
        self.render_apps(state)
        self.existing_tree.delete(*self.existing_tree.get_children())
        owned = {ip + "/32" for ip in state["routes"]}
        for route in sorted(snapshot["routes"], key=lambda item: item["prefix"]):
            if (route["interface_index"] == snapshot["interface_index"] and
                route["gateway"] == snapshot["gateway"] and route["prefix"] != "0.0.0.0/0" and
                route["prefix"] not in owned):
                self.existing_tree.insert("", "end", values=(route["prefix"], route["gateway"]))
        self.status.set(notice or tr("Regular connection: {name} · {gateway}", name=snapshot['interface_name'], gateway=snapshot['gateway']))

    def selected_domain(self):
        selected = self.domains.selection()
        return selected[0] if selected else None

    def show_details(self):
        self.details.configure(state="normal")
        self.details.delete("1.0", "end")
        domain = self.selected_domain()
        if domain:
            record = load_state()["domains"].get(domain, {})
            lines = []
            for host, ips in record.get("hosts", {}).items():
                lines.append(f"{host}: {', '.join(ips)}")
            lines.append(tr("IPs can change. If the website stops working, select Refresh selected IPs."))
            self.details.insert("1.0", "\n".join(lines))
        else:
            self.details.insert("1.0", tr("Select a domain to see its addresses."))
        self.details.configure(state="disabled")

    def add(self):
        try:
            domain = normalize_domain(self.domain_value.get())
        except ValueError as exc:
            messagebox.showerror(tr("Website address"), str(exc))
            return
        self.start(lambda: add_or_refresh(domain), lambda notice: self.reload(notice))

    def update(self):
        domain = self.selected_domain()
        if domain:
            self.start(lambda: add_or_refresh(domain), lambda notice: self.reload(notice))

    def delete(self):
        domain = self.selected_domain()
        if domain:
            self.start(lambda: delete_domain(domain), lambda notice: self.reload(notice))

    def add_from_catalog(self):
        selected = self.catalog_tree.selection()
        if selected:
            domain = selected[0]
            self.start(lambda: add_or_refresh(domain), lambda notice: self.reload(notice))


def main():
    if sys.platform != "win32":
        raise SystemExit("Программа работает в Windows.")
    if len(sys.argv) == 3 and sys.argv[1] == "--self-check":
        report = {"catalog_entries": len(load_catalog()),
                  "gateway": run_bridge("Snapshot")["gateway"],
                  "bridge_present": BRIDGE.is_file(),
                  "in_process_router": True}
        Path(sys.argv[2]).write_text(json.dumps(report), encoding="utf-8")
        return
    if not ctypes.windll.shell32.IsUserAnAdmin():
        params = subprocess.list2cmdline(([str(Path(__file__).resolve())] if not getattr(sys, "frozen", False) else []) + ["--elevated"])
        result = ctypes.windll.shell32.ShellExecuteW(None, "runas", sys.executable, params, str(APP_DIR), 1)
        if result <= 32:
            raise SystemExit("Для управления маршрутами нужны права администратора.")
        return
    if len(sys.argv) == 3 and sys.argv[1] == "--routing-smoke":
        target = shutil.which("curl.exe")
        if not target:
            raise SystemExit("curl.exe is unavailable.")

        def external_ip():
            result = subprocess.run([target, "--ipv4", "--silent", "--show-error", "--max-time", "12",
                                     "https://api.ipify.org"], capture_output=True, text=True, timeout=15)
            return {"exit_code": result.returncode, "address": result.stdout.strip(), "error": result.stderr.strip()}

        report = {"vpn": external_ip()}
        try:
            snapshot = run_bridge("Snapshot")
            app_routing.ROUTER.configure({target: "smoke"}, snapshot["interface_index"],
                                         snapshot["interface_ip"], snapshot.get("interface_ip6"))
            time.sleep(0.5)
            report["direct"] = external_ip()
            report["translated_packets"] = app_routing.ROUTER.stats["outbound_rewritten"]
            report["restored_packets"] = app_routing.ROUTER.stats["inbound_rewritten"]
            report["error"] = app_routing.ROUTER.last_error
        finally:
            app_routing.ROUTER.stop()
            Path(sys.argv[2]).write_text(json.dumps(report), encoding="utf-8")
        return
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateMutexW.argtypes = (ctypes.c_void_p, ctypes.c_bool, ctypes.c_wchar_p)
    kernel32.CreateMutexW.restype = ctypes.c_void_p
    kernel32.CloseHandle.argtypes = (ctypes.c_void_p,)
    mutex = kernel32.CreateMutexW(None, False, "Local\\DirectLaneSingleInstance")
    if not mutex:
        raise OSError(ctypes.get_last_error(), "Could not create the app lock.")
    if ctypes.get_last_error() == 183:
        messagebox.showinfo("DirectLane", tr("DirectLane is already running."))
        kernel32.CloseHandle(mutex)
        return
    root = tk.Tk()
    if ICON_PATH.is_file():
        root.iconbitmap(default=str(ICON_PATH))
    try:
        Window(root)
    except Exception as exc:
        messagebox.showerror(tr("Could not open the app"), str(exc))
        root.destroy()
        kernel32.CloseHandle(mutex)
        return
    try:
        root.mainloop()
    finally:
        app_routing.ROUTER.stop()
        kernel32.CloseHandle(mutex)


if __name__ == "__main__":
    main()
