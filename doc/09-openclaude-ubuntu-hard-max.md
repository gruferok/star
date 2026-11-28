# Отключение hard-max запроса OpenClaude на Ubuntu-сервере

**Что отключаем:** сообщение `Query reached the hard maximum runtime and was stopped before completion.` — жёсткий потолок жизни одного хода (по умолчанию 30 минут). В коде он читается **только из переменной окружения** `OPENCLAUDE_QUERY_HARD_MAX_MS` (миллисекунды), пути через `settings.json`, `/config` или CLI-флаг не существует. Истинного `off` нет — максимум `2147483647` мс (≈ 24,8 дня). Ставим его.

**Исходники (проверено по коду):**
- `src/utils/queryGuardConfig.ts:181-202` — `getQueryGuardOptionsFromEnv()` читает hard max только из `process.env`.
- `src/screens/REPL.tsx:1054` — `new QueryGuard(getQueryGuardOptionsFromEnv())` — единственное место создания guard.
- `src/utils/QueryGuard.ts:49,150-152` — дефолт `DEFAULT_QUERY_HARD_MAX_MS = 30*60*1000`, применяется, если ENV нет.
- `src/utils/queryGuardConfig.ts:15` — максимум `MAX_CONFIGURABLE_QUERY_HARD_MAX_MS = 0x7fffffff`.

---

## Шаг 1. Определить шелл

```bash
echo $SHELL
```

`/bin/bash` → bash, `/bin/zsh` → zsh. (Скрипт шага 2 покрывает оба.)

## Шаг 2. Вписать экспорт в профиль пользователя

```bash
grep -q 'OPENCLAUDE_QUERY_HARD_MAX_MS' ~/.bashrc ~/.zshrc 2>/dev/null || \
  printf 'export OPENCLAUDE_QUERY_HARD_MAX_MS=2147483647\n' >> \
  $( [ -f ~/.zshrc ] && echo ~/.zshrc || echo ~/.bashrc )
```

Команда идемпотентная — повторный запуск не создаст дубль.

## Шаг 3. (Опционально) Системный уровень — все логины, все пользователи

```bash
grep -q 'OPENCLAUDE_QUERY_HARD_MAX_MS' /etc/environment || \
  echo 'OPENCLAUDE_QUERY_HARD_MAX_MS=2147483647' | sudo tee -a /etc/environment
```

Формат `/etc/environment` — строго `ИМЯ=ЗНАЧЕНИЕ` (без `export`, без кавычек). PAM читает его при каждом логине (SSH, tty).

## Шаг 4. Применить

```bash
# текущий терминал:
source ~/.bashrc        # или source ~/.zshrc
```

Новые SSH-сессии/терминалы подхватят сами. Для уже открытых — либо `source`, либо закрыть/открыть.

## Шаг 5. Проверка

```bash
echo "$OPENCLAUDE_QUERY_HARD_MAX_MS"
```

Ожидание: `2147483647`. Если пусто — шаг 2 не применён к этому шеллу (проверьте `echo $SHELL`).

Проверка на уровне движка: запустить `openclaude` и убедиться, что в лог **не** уходит warning вида `OPENCLAUDE_QUERY_HARD_MAX_MS invalid value ...` — он появляется только при невалидном значении, значит валидное прочитано.

## Шаг 6. (Опционально) Выключить и мягкий таймаут простоя

Пока не трогали — после 5 минут бездействия сработает `Query timed out before completion.` (idle-timeout). Если и его не надо:

```bash
printf 'export OPENCLAUDE_QUERY_IDLE_TIMEOUT_MS=2147483647\n' >> ~/.bashrc
# системно (в /etc/environment, без export):
echo 'OPENCLAUDE_QUERY_IDLE_TIMEOUT_MS=2147483647' | sudo tee -a /etc/environment
```

---

## Подводные камни (проверены в коде)

1. **Значение > `2147483647`** — отклоняется с warning'ом, срабатывает дефолт 30 мин (`queryGuardConfig.ts:167-176`). Не писать `9999999999`.
2. **Не число / пустая строка** — тоже warning + дефолт (`queryGuardConfig.ts:144`).
3. **Bash-таймауты команд не вырастут.** `BASH_MAX_TIMEOUT_MS` и `BASH_DEFAULT_TIMEOUT_MS` жёстко закопаны в константу 30 мин (`src/utils/timeouts.ts:9-11` — `Math.min(..., DEFAULT_QUERY_HARD_MAX_MS)`), ENV hard max их не поднимает. Для длинных команд — `run_in_background`.
4. **ENV приоритетнее конфига**: окружение побеждает сохранённые настройки (`queryGuardConfig.ts:99-115`).
5. **Подвес не спасает**: время в фоне суммируется в дедлайн (`QueryGuard.ts:659-664`), т.е. backgrounding не обходит hard max даже при дефолте.
6. После отключения ход, застрявший в бесконечном цикле tool-calls, не будет резаться автоматически — только вручную (Esc / Stop).
