# Розробка
```
pip install -r requirements-dev.txt
pytest && ruff check .
python main.py            # звичайний режим
python main.py --portable # дані поруч із програмою
```
Збірка: див. `.github/workflows/build.yml` (PyInstaller one-folder, `--add-data "resources;resources"`).
