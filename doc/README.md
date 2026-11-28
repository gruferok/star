# Архитектурная и параметрическая документация

Данная директория содержит исчерпывающее техническое руководство по всей кодовой базе:
1. **Control plane (панель razrab)** — сервер наблюдения, ядро управления процессами ConPTY, автоматика, KILLER, сессии, удалённые узлы, оркестрация, консультант.
2. **OpenClaude CLI** — открытый агентный терминал, все переменные окружения, флаги командной строки, встроенные инструменты (tools), хуки (hooks), MCP-серверы, интеграции провайдеров и мобильное приложение-пульт.

---

## Структура документации

| Файл | Область | Описание |
|---|---|---|
| [`01-core.md`](01-core.md) | Ядро панели | `server.py`, `config.json`, CLI-аргументы, SQLite, все HTTP/WS ручки, таймеры, ротация логов `logrot.py`, автозапуск |
| [`02-sessions.md`](02-sessions.md) | Сессии и ConPTY | `supervisor.py`, `live.py`, `discovery.py`, `reader.py`, `revive.py`, `turns.py`, жизненный цикл, кодировки |
| [`03-rules-alarms.md`](03-rules-alarms.md) | Автоматика | `rules.py`, `alarms.py`, `scheduler.py`, `projection.py`, `limits.py`, формулы прогноза расхода |
| [`04-killer.md`](04-killer.md) | KILLER | `killer.py`, `killer_engine.py`, `assigned.py`, активатор окна, режимы выжимки, /api/ladder |
| [`05-nodes-uzel.md`](05-nodes-uzel.md) | Узлы и uzel | Go-демон `uzel/`, протокол обмена, инвентаризация, politeness, бандлы задач, сетевые фильтры, `nodes.py` |
| [`06-delegate-router-consult.md`](06-delegate-router-consult.md) | Делегирование и сервисы | `delegate.py`, балансировщик `router.py`, консультант `consult/`, оркестратор, MCP-обёртки |
| [`07-openclaude-config.md`](07-openclaude-config.md) | OpenClaude: Конфиг | Все переменные окружения (ENV), схема `settings.json`, провайдеры моделей, маршрутизация, gRPC |
| [`08-openclaude-cli-tools-phone.md`](08-openclaude-cli-tools-phone.md) | OpenClaude: CLI, Tools, MCP, Phone | Все флаги CLI, встроенные инструменты, хуки, MCP-клиент, инжектор, расширения браузера, Android-пульт |
| [`09-openclaude-ubuntu-hard-max.md`](09-openclaude-ubuntu-hard-max.md) | OpenClaude: Отключение hard-max | Происхождение ошибки «Query reached the hard maximum runtime...» и как её отключить на Ubuntu-сервере (`OPENCLAUDE_QUERY_HARD_MAX_MS`) |

---

## Принципы составления
- **Полнота параметров**: для каждого параметра указаны точное имя, тип, значение по умолчанию (из кода), допустимые диапазоны/значения и эффект изменения.
- **Привязка к коду**: каждый параметр и алгоритм снабжён ссылкой на первоисточник в формате `файл:номер_строки`.
- **Практические чек-листы**: каждый раздел завершается списком инструкций «Как поменять X» с готовыми командами и примерами конфигурации.
