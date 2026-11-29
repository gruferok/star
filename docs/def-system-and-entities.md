# docs/def-system-and-entities.md — система определений (Def, Spell, корабли, модули, предметы)

## Иерархия базовых классов

Базовые определения находятся в `sys_data/gamedata/def/base_defs.lua` (загружается
из `main.lua` после `designersdefs.lua`). Ключевые базы:

| Базовый класс | Описание |
|---------------|----------|
| `Def.BaseEntity` | Базовая сущность (`class = "BaseEntity"`) |
| `Def.ModelEntity` | Сущность с моделью (`class = "BaseEntity"`) |
| `Def.ScenePhysicsEntity` | Физическая сущность сцены |
| `Def.Ship_Base` | Базовый прототип корабля (`class = "SpaceShip"`) |
| `Def.EffectEntity` | Эффект (`class = "EffectEntity"`) |

Пример из `base_defs.lua`:

```lua
---------- Base ----------
Def.BaseEntity = {
    class        = "BaseEntity",
    in_editor    = false,
}

---------- Базовый прототип для всех кораблей ----------
Def.Ship_Base = {
    class            = "SpaceShip",
    damageable       = true,
    ship_tier        = 1,
    health           = 1.0,
    weapon_slots     = 2,
    spawn_timeout    = 15,
    ...
}
```

## Механизм наследования `inherit` и системы оверрайдов

### `inherit`

Корпоративные определения могут наследовать поля от базового класса через поле
`inherit`. Разрешение наследования выполняется `ai.FixupEntityDefs("Def",
"DefExtension")` в конце `main.lua`. Для корабля (`class == "SpaceShip"`)
поля (например, `health`, `spawn_timeout`, `damageable`) наследуются от
`Ship_Base` / промежуточных баз, если не переопределены в самом корабле.

Пример (`data/gamedata/def/objects/ships.lua:207`):

```lua
Def.Ship_Interceptor_T1 = {
    inherit = "Ship_Base",
    ... -- поля, специфичные для перехватчика T1
}
```

### `DefExtension` / `SpellExtension`

Оверрайды по иерархии имён (разделитель `_`). Struktura:

```lua
DefExtension = {
    BlastWave = {
        Cruise = { sound = "sound/weapons/torpedo_explosion" },
        ...
    },
    Module = { ... },
    Projectile = { ... },
}
```

`ai.FixupEntityDefs` разбивает имя дефа на сегменты по `_` и дерево `DefExtension`,
после чего применяет найденные поля (если они ещё не заданы в дефе).

Пример: `Def.BlastWave_Cruise_Learn_Mk1` получает
`DefExtension.BlastWave.Cruise.sound = "sound/weapons/torpedo_explosion"`.

## Анатомия корабля

Корабли описываются в `data/gamedata/def/objects/ships.lua` (и смежных
файлах объектов). Ключевые поля корабля:

| Поле | Описание |
|------|----------|
| `class` | `"SpaceShip"` |
| `ship_tier` | Тир корабля (1-5) |
| `health` | Здоровье (задается через модуль ARMOR) |
| `weapon_slots` | Количество weapon-слотов |
| `slot_bones` | Привязка слотов к костям модели (`ai.SpaceShipModuleSlot.*`) |
| `default_modules` | Модули по умолчанию (ссылки на определения в `Def`) |
| `default_icon` | Иконка в магазине |
| `faction` | Фракция: `fed` / `imp` / `jer` / `prec` |

Слоты модулей используют энумы `ai.SpaceShipModuleSlot`:
`PRIMARY_WEAPON_01`, `SECONDARY_WEAPON`, `CAPACITOR`, `SHIELD`, `ARMOR`, `CPU`,
`ENGINE` и т.д.

## Анатомия модулей, оружия и заклинаний

Модули и оружие — в `data/gamedata/def/objects/modules_*.lua` и
`data/gamedata/def/ex/*.lua` (например, `plasma.lua`, `railgun.lua`,
`laser.lua`, `engine.lua`, `shield.lua`).

Процедурная генерация:
- дизайнерские функции `designers.*_grades` и `sys.new` создают варианты модулей
  по тирам;
- табличные экспорты `def/ex/*.lua` задают характеристики снарядов,
  взрывов, снаряжения;
- `data/gamedata/spell/spell.lua` и `def/ex/*_spell.lua` — заклинания.

Пример модуля (`data/gamedata/def/ex/plasma.lua`):

```lua
Plasmagun = {
    _muzzleflash_color = { kinetic = "57 118 255 128", ... },
    shot_effect = "particles/weapons/plasma/muzzle",
    Autofire = {
        projectile = "Projectile_AutoPlasma",
        ...
    },
    Basic = {
        projectile = "Projectile_BasicPlasma",
        ...
    },
    ...
}
```

## Система идентификаторов и тегов

| Файл | Назначение |
|------|------------|
| `data/gamedata/shared/def_ids.lua` | `DefId` — числовые идентификаторы определений |
| `data/gamedata/shared/entity_tags.lua` | Теги сущностей для catégorизации |

`DefId` заполняется валидными числовыми ID (проверяется в L2-тесте).

## Практические рецепты

### Как проинспектировать корабль/модуль/оружие

```bash
# Сводка по всем определениям
./tools/luajit/luajit tools/inspect_def.lua stats

# Все поля конкретной сущности (после FixupEntityDefs)
./tools/luajit/luajit tools/inspect_def.lua get Ship_Base
./tools/luajit/luajit tools/inspect_def.lua get Weapon_Plasmagun_Basic_T4_Mk1

# Поиск по подстроке имени и/или классу
./tools/luajit/luajit tools/inspect_def.lua search Plasmagun
./tools/luajit/luajit tools/inspect_def.lua search "Weapon_" --class=AutoGun
```

### Как проверить ссылочную целостность

Все ссылки из `default_modules` кораблей и слотов должны указывать на
существующие определения в `Def` (проверяется в L2-тесте, 10 951 ссылок,
0 битых).

### Как добавить корабль

1. Создайте запись `Def.НовыйКорабль` в `data/gamedata/def/objects/ships.lua`
   с `inherit = "Ship_Base"` (или производным базовым классом).
2. Укажите `class = "SpaceShip"`, `ship_tier`, `weapon_slots`,
   `slot_bones`, `default_modules`.
3. Убедитесь, что все модули в `default_modules` существуют в `Def`.
4. Прогоните `./tools/luajit/luajit tests/run_all.lua` (L2 должен быть зелёным).

### Как добавить модуль/оружие

1. Добавьте определение в соответствующий `data/gamedata/def/ex/*.lua`
   (например, `plasma.lua`) или `modules_*.lua`.
2. Для процедурно генерируемых вариантов используйте `designers.*_grades`.
3. Проверьте, что деф появился в `Def` (префиксы `Weapon_`, `Module_`,
   `Projectile_` — проверяются в L2-тесте).
