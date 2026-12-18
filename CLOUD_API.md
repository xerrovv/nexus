# NEXUS Cloud — контракт API (v1)
Реального бекенду немає; працює локальний провайдер. Будь-який бекенд має:
- віддавати **HTTPS** GET `{"version":1,"apps":[{"id","name","category","publisher"}]}` (≤1 МБ);
- `id` — офіційний ідентифікатор winget; `category` — зі списку: Browsers, Communication, Gaming, Multimedia, Productivity, Archives, Hardware monitoring, Development, Security, Utilities;
- не містити виконуваних команд — клієнт сам будує команду winget та питає підтвердження.
Клієнт: тайм-аут 10 с, ліміт частоти, кеш із терміном дії, відкат на локальний каталог. Без облікового запису, без телеметрії, нічого не завантажується з комп’ютера користувача.
