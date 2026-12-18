# NEXUS Windows Toolkit

Інструмент для Windows 10/11 x64 на Python + PySide6: оптимізація, драйвери, оновлення, програми, ремонт, мережа, безпека, відновлення.

## Статус
Версія 0.3.0: код усіх розділів написано; логіку перевірено тестами, але інтерфейс і Windows-виклики потребують перевірки на реальній Windows. Див. ROADMAP.md (що не реалізовано).

## Можливості
- **Головна:** реальні показники (CPU, RAM, диски, uptime, мережа, GPU, температура за наявності датчиків) та SMART SCAN із конкретними рекомендаціями.
- **Оптимізація / Ігри:** лише безпечні параметри поточного користувача (Game Mode, Game Bar DVR, рекламний ID, рекомендації), з поточним/рекомендованим значенням, застосуванням і поверненням. HAGS — лише перегляд. Очищення temp та кошика.
- **Драйвери:** інвентар (Hardware/Device ID, версія, дата, підпис), проблемні пристрої, пошук і встановлення лише через Windows Update після точки відновлення; відкат — через диспетчер пристроїв.
- **Windows Update**, **Програми** (+ winget), **Ремонт** (SFC, DISM, CHKDSK у режимі читання), **Мережа** (ping, tracert, nslookup, ipconfig, реальний speed test), **Безпека** (лише читання), **Restore Center**, **Початкове налаштування** (профілі з попереднім переглядом).

Захист Windows (Defender, Firewall, SmartScreen) не вимикається. Кожна дія показує команду та просить підтвердження.

## Документація
ARCHITECTURE.md, SECURITY.md, DEVELOPMENT.md, USER_GUIDE.md, ROADMAP.md.

## Розробка
```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements-dev.txt
pytest
ruff check .
python main.py
```

## Збірка EXE
GitHub Actions (`.github/workflows/build.yml`) збирає `dist/NEXUS.exe` при push у `main`, публікації Release або вручну (Actions → Build NEXUS → Run workflow). Файл завантажується як artifact.
Локально: `pyinstaller --onefile --windowed --name NEXUS --uac-admin main.py`.

## Створення репозиторію та Release
1. `git init && git add . && git commit -m "NEXUS"`; створіть репозиторій на GitHub; `git remote add origin <url>`; `git push -u origin main`.
2. Дочекайтеся зеленої збірки у вкладці Actions, завантажте artifact `NEXUS-exe`.
3. GitHub → Releases → Draft a new release → тег `v0.1.0` → Publish: workflow додасть `NEXUS.exe` до релізу.

## Інструкція користувача
Запускайте NEXUS.exe від імені адміністратора (запит UAC з’являється автоматично). Розділи ліворуч; кожна зміна — через підтвердження, скасування — у Restore Center. Логи: `%APPDATA%\NEXUS\logs\nexus.log`.
