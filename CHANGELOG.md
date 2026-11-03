# История изменений / Changelog

## 0.2.0-rc.4 — 2026-11-03

- При включении обхода для уже запущенного приложения DirectLane сбрасывает его существующие TCP-соединения через VPN. Приложение может подключиться снова через обычный адаптер без перезапуска.
- Исправлена проверка на Microsoft Edge: после применения правила старые соединения браузера больше не удерживают VPN-маршрут.

## 0.2.0-rc.3 — 2026-11-03

- Обход для приложений перенесён в процесс DirectLane. Отдельный `TrafikRuler.exe` и .NET больше не используются.
- Правила для запущенных программ применяются через WinDivert для TCP/UDP по IPv4 и IPv6; сохранён выбор программы из списка процессов.
- Добавлена вкладка приложений и выбор из списка запущенных программ с поиском по названию, окну и пути. Несколько процессов одного `.exe` объединены; закрытую программу можно выбрать по файлу.

## 0.1.2 — 2026-11-03

- Исправлена вставка через `Ctrl+V` в поле адреса и поиске по каталогу при русской раскладке.

## 0.1.1 — 2026-10-02

- Каталог расширен до 42 сайтов. Добавлен поиск по русскому и английскому названию и домену.
- Обновлён значок программы и исправлена инструкция по сборке.

## 0.1.0 — 2026-10-02

- Первый выпуск: обход VPN для выбранных сайтов через маршруты IPv4, каталог, обновление адресов и интерфейс на двух языках.

## English

### 0.2.0-rc.4 — 2026-11-03

- When bypass is enabled for a running app, DirectLane resets its existing TCP connections through the VPN. The app can reconnect through the regular adapter without restarting.
- Fixed Microsoft Edge routing after applying a rule: existing browser connections no longer keep using the VPN path.

### 0.2.0-rc.3 — 2026-11-03

- Moved application routing into the DirectLane process. A separate `TrafikRuler.exe` and .NET are no longer used.
- Running-program rules use WinDivert for TCP/UDP over IPv4 and IPv6; the process picker remains available.
- Added an Applications tab and a running-program picker with search by name, window title, and path. Processes sharing an `.exe` are grouped; closed programs can be selected by file.

### 0.1.2 — 2026-11-03

- Fixed `Ctrl+V` in the address field and catalog search while a Russian keyboard layout is active.

### 0.1.1 — 2026-10-02

- Expanded the catalog to 42 sites and added search by English name, Russian name, and domain.
- Updated the app icon and corrected the build instructions.

### 0.1.0 — 2026-10-02

- Initial release: IPv4 route-based website bypass, catalog, address refresh, and a bilingual interface.
