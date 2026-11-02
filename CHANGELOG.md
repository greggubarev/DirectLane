# История изменений / Changelog

## 0.2.0-rc.2 — 2026-11-03

- Добавлен выбор программы из списка запущенных процессов с поиском по названию, заголовку окна и пути.
- Несколько процессов одного `.exe` объединены. Фоновые процессы показываются по запросу; выбор файла `.exe` сохранён для закрытых программ.

## 0.2.0-rc.1 — 2026-11-03

- Добавлена вкладка для выбора установленных программ по `.exe`, просмотра и удаления правил обхода VPN.
- Сетевой механизм для маршрутизации приложений включён в сборку DirectLane; отдельная установка не требуется.
- Правила сайтов и приложений хранятся раздельно; список сайтов и пользовательские правила сетевого компонента сохраняются.

## 0.1.2 — 2026-11-03

- Исправлена вставка через `Ctrl+V` в поле адреса и поиске по каталогу при русской раскладке.

## 0.1.1 — 2026-10-02

- Каталог расширен до 42 сайтов. Добавлен поиск по русскому и английскому названию и домену.
- Обновлён значок программы и исправлена инструкция по сборке.

## 0.1.0 — 2026-10-02

- Первый выпуск: обход VPN для выбранных сайтов через маршруты IPv4, каталог, обновление адресов и интерфейс на двух языках.

## English

### 0.2.0-rc.2 — 2026-11-03

- Added a running-program picker with search by name, window title, and path.
- Grouped processes sharing an `.exe`, added an option to show background processes, and kept file browsing for programs that are not running.

### 0.2.0-rc.1 — 2026-11-03

- Added an Applications tab to select installed `.exe` files, view rules, and remove application bypass rules.
- The application routing engine is bundled with DirectLane; no separate installation is required.
- Website and application rules are stored separately; existing websites and unrelated engine rules are preserved.

### 0.1.2 — 2026-11-03

- Fixed `Ctrl+V` in the address field and catalog search while a Russian keyboard layout is active.

### 0.1.1 — 2026-10-02

- Expanded the catalog to 42 sites and added search by English name, Russian name, and domain.
- Updated the app icon and corrected the build instructions.

### 0.1.0 — 2026-10-02

- Initial release: IPv4 route-based website bypass, catalog, address refresh, and a bilingual interface.
