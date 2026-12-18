# Архітектура
- `app/` — запуск, конфіг, шляхи (портативний режим), локалізація (`i18n.py`, переклади в `resources/translations`).
- `core/` — бізнес-логіка без UI: optimizer, drivers, windows_update, software_manager, network, security, diagnostics, cleaner, backup (журнал), database (SQLite з міграціями).
- `services/` — `command_runner` (без shell, таймаут, скасування), логування.
- `ui/` — PySide6: вікно, сторінки, спільні віджети; довгі операції лише через `Worker`.
Модулі `core` не імпортують `ui` і тестуються окремо; реєстр підміняється через `RegistryBackend`.
## Дані
SQLite (`nexus.db`, `PRAGMA user_version` = версія схеми) + `settings.json`. Портативний режим: `--portable` або файл `portable.flag` поруч з EXE → дані в `./data`.
