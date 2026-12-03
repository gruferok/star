# docs/server-and-cloud.md — серверный кластер (`cloud/`) и конфигурация платформы

## Архитектура серверных демонов

Каталог `cloud/` содержит `20` исполняемых модулей (`*.exe`) серверного кластера:

| Демон | Назначение |
|-------|------------|
| `Hub.exe` | Центральный узел (оркестрация) |
| `MatchMaker.exe` | Матчмейкинг |
| `EarlyMatchMaker.exe` | Ранний матчмейкинг |
| `LobbyServer.exe` | Лобби |
| `Shard.exe` | Шард (экземпляр игрового мира) |
| `Universe.exe` | Вселенная (мета-сервер) |
| `ZoneCoordinator.exe` | Координатор зон |
| `ChatServer.exe` | Чат |
| `QuestServer.exe` | Квесты |
| `Authenticator.exe` | Аутентификация |
| `ClanServer.exe` | Кланы |
| `AdventureServer.exe` | Приключения |
| `AchievementServer.exe` | Достижения |
| `LeaderboardServer.exe` | Таблицы лидеров |
| `GameRewardDispencer.exe` | Выдача наград |
| `LoadBalancer.exe` | Балансировщик нагрузки |
| `ConfigServer.exe` | Сервер конфигураций |
| `StatServer.exe` | Сервер статистики |
| `Tournament.exe` | Турниры |
| `ScriptsServer.exe` | Сервер скриптов |

Выделенные игровые сессии и их параметры настраиваются через `cloud/data/dediserver.cfg`
и функцию `ConfigureDediServer()` в `default_platform_config.lua` (отдельный
`DedicatedServer.exe` в репозитории отсутствует). Оркестрация локального запуска —
через `win64/local_server.xml` и `win64/launch_server_and_db.bat`. Запуск БД —
`cloud/mongodb/launch.bat` (каталог `cloud/mongodb/`).

## Конфигурационные файлы `cloud/data/*.cfg` (`14` файлов)

| Файл | Назначение |
|------|------------|
| `common.cfg` | Общие настройки |
| `hub.cfg`, `shard.cfg`, `dediserver.cfg` | Конфиги центрального узла, шарда и выделенного сервера |
| `matchmaker.cfg`, `zone_coordinator.cfg` | Настройки матчмейкера и координатора зон |
| `lobby_server.cfg`, `chat_server.cfg` | Конфиги лобби и чата |
| `authenticator.cfg`, `loadbalancer.cfg` | Конфиги аутентификации и балансировщика |
| `quest_server.cfg`, `achievement_server.cfg`, `statserver.cfg` | Конфиги квестов, достижений и статистики |
| `game_reward_dispencer.cfg` | Конфиг сервиса наград |

В `cloud/data/` также лежат `39` XML-таблиц (`*.xml`, см. `docs/gameplay-and-shared-data.md`).

## Устройство `cloud/data/default_platform_config.lua`

Главный серверный конфиг (`cloud/data/default_platform_config.lua`, `2368` строк).
Содержит:

- `cvars.*` — глобальные серверные переменные (вес игрока MMV, ограничения сквадов,
  регионы, low-online режим, отладка, награды и т.д.);
- `queuesConfigLo` / `queuesConfig` — списки очередей матчмейкера (низкий и обычный
  онлайн);
- функции `Configure*()` — настройка каждого демона;
- `InstantiateQueueTemplate(template, minMMRank, maxMMRank, ...)` — генерация записи
  очереди из шаблона;
- функции мода `GODMODE_MOD_SERVER_V7`: `inferGroupFromQueueFlags`, `loadModLiveFile`,
  `applyModLiveCfg`, `ConfigureDediServerFlags`, `ReloadModLiveConfig`.

### Функции `Configure*`

| Функция | Назначение |
|---------|------------|
| `ConfigureMatchmaker()` | Матчмейкер и очереди |
| `ConfigureHub()` | Центральный узел |
| `ConfigureDediServer()` / `ConfigureDediServerFlags()` | Выделенный сервер и live-флаги мода |
| `ConfigureShard()` | Шард (расписание всех 12 потасовок 24/7 и лимиты) |
| `ConfigureLobbyServer()` | Лобби |
| `ConfigureChatServer()` | Чат |
| `ConfigureUniverse()` | Вселенная |
| `ConfigureQuestServer()` | Квесты |
| `ConfigureAchievementServer()` | Достижения |
| `ConfigureLeaderboardServer()` | Таблицы лидеров |
| `ConfigureLoadBalancer()` | Балансировщик |
| `ConfigureGRD()` | Награда |
| `ConfigureTournament()` | Турниры |
| `ConfigureClanServer()` | Кланы |
| `ConfigureAdventureServer()` | Приключения |
| `ConfigureZoneCoordinator()`, `ConfigureZoneInstance()` | Зоны |
| `ConfigureScriptsServer()` | Сервер скриптов |

Связь с `docs/matchmaking.md`: ключевые `cvars` матчмейкера
(`cvars.mm_botsCount`, `cvars.store_allowAllItemsForBying`, `cvars.mm_enablePveRaids`,
`cvars.rate_exp`, `cvars.rate_cred` и т.д.) описаны там.

## Запуск и веб-управление

```bash
# Windows (локальный кластер и MongoDB)
win64/launch_server_and_db.bat
cloud/mongodb/launch.bat

# Веб-конфигуратор мода (Linux/Windows, порт 3000)
npm run dev
```

В корне при запуске в песочнице не трогать: `state.db*`, `panel.stdout.log`,
`consult.stdout.log`, `config.json`, `shells.json`.

