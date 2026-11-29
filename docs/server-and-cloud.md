# docs/server-and-cloud.md — серверный кластер (cloud/) и конфигурация платформы

## Архитектура серверных демонов

Каталог `cloud/` содержит бинарники серверных демонов:

| Демон | Назначение |
|-------|------------|
| `Hub.exe` | Центральный узел (оркестрация) |
| `MatchMaker.exe` | Матчмейкинг |
| `DedicatedServer.exe` | Выделенный игровой сервер |
| `LobbyServer.exe` | Лобби |
| `Shard.exe` | Шард (экземпляр игрового мира) |
| `Universe.exe` | Вселенная (мета-сервер) |
| `ChatServer.exe` | Чат |
| `QuestServer.exe` | Квесты |
| `Authenticator.exe` | Аутентификация |
| `ClanServer.exe` | Кланы |
| `AdventureServer.exe` | Приключения |
| `AchievementServer.exe` | Достижения |
| `GameRewardDispencer.exe` | Награда |
| `LoadBalancer.exe` | Балансировщик нагрузки |
| `ConfigServer.exe`, `StatServer.exe`, `Tournament.exe`, `ZoneCoordinator.exe` | Вспомогательные сервисы |
| `ScriptsServer.exe` | Сервер скриптов |
| `EarlyMatchMaker.exe` | Ранний матчмейкинг |

Оркестрация через `win64/local_server.xml` и `launch_server.bat`. Запуск БД —
`launch_mongodb.bat` (каталог `cloud/mongodb`).

## Конфигурационные файлы cloud/data/*.cfg

| Файл | Назначение |
|------|------------|
| `common.cfg` | Общие настройки |
| `hub.cfg`, `shard.cfg`, `dediserver.cfg` | Конфиги демонов |
| `matchmaker.cfg` | Настройки матчмейкера |
| `lobby_server.cfg`, `chat_server.cfg` | Конфиги лобби и чата |
| `quest_server.cfg`, `statserver.cfg` | Конфиги квестов и статистики |
| `game_reward_dispencer.cfg` | Конфиг награды |

## Устройство cloud/data/default_platform_config.lua

Главный серверный конфиг (`cloud/data/default_platform_config.lua`, 2219 строк).
Содержит:

- `cvars.*` — глобальные серверные переменные (вес игрока MMV, ограничения сквадов,
  регионы, low-online режим, отладка, награды и т.д.);
- `queuesConfigLo` / `queuesConfig` — списки очередей матчмейкера (низкий и обычный
  онлайн);
- функции `Configure*()` — настройка каждого демона;
- `InstantiateQueueTemplate(template, minMMRank, maxMMRank, ...)` — генерация записи
  очереди из шаблона.

### Функции Configure*

| Функция | Назначение |
|---------|------------|
| `ConfigureMatchmaker()` | Матчмейкер и очереди |
| `ConfigureHub()` | Центральный узел |
| `ConfigureDediServer()` | Выделенный сервер |
| `ConfigureShard()` | Шард |
| `ConfigureLobbyServer()` | Лобби |
| `ConfigureChatServer()` | Чат |
| `ConfigureUniverse()` | Вселенная |
| `ConfigureQuestServer()` | Квесты |
| `ConfigureAchievementServer()` | Достижения |
| `ConfigureLoadBalancer()` | Балансировщик |
| `ConfigureGRD()` | Награда |
| `ConfigureTournament()` | Турниры |
| `ConfigureClanServer()` | Кланы |
| `ConfigureAdventureServer()` | Приключения |
| `ConfigureZoneCoordinator()`, `ConfigureZoneInstance()` | Зоны |
| `ConfigureScriptsServer()` | Сервер скриптов |

Связь с `docs/matchmaking.md`: ключевые cvars матчамера
(`cvars.mm_botsCount`, `cvars.store_allowAllItemsForBying`, `cvars.mm_enablePveRaids`,
`cvars.rate_exp`, `cvars.rate_cred` и т.д.) описаны там.

## Запуск

```bash
win64/launch_server_and_bat.bat     # сервер + БД
cloud/launch_mongodb.bat             # только MongoDB
```

В корне не трогать: `state.db*`, `panel.stdout.log`, `consult.stdout.log`,
`config.json`, `shells.json`.
