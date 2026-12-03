# docs/def-system-and-entities.md — система определений (Def, Spell, корабли, модули, предметы)

## Иерархия базовых классов

Движковые базовые сущности находятся в `sys_data/gamedata/def/base_defs.lua`
(загружается из `main.lua` после `designersdefs.lua`), а базовый прототип
кораблей `Def.Ship_Base` — в `data/gamedata/def/objects/ships.lua`. Ключевые базы:

| Базовый класс | Файл | Описание |
|---------------|------|----------|
| `Def.BaseEntity` | `sys_data/gamedata/def/base_defs.lua` | Базовая сущность (`class = "BaseEntity"`) |
| `Def.ModelEntity` | `sys_data/gamedata/def/base_defs.lua` | Сущность с моделью (`class = "BaseEntity"`) |
| `Def.ScenePhysicsEntity` | `sys_data/gamedata/def/base_defs.lua` | Физическая сущность сцены |
| `Def.EffectEntity` | `sys_data/gamedata/def/base_defs.lua` | Эффект (`class = "EffectEntity"`) |
| `Def.Ship_Base` | `data/gamedata/def/objects/ships.lua` | Базовый прототип корабля (`class = "SpaceShip"`) |

Примеры из `sys_data/gamedata/def/base_defs.lua:26` и `data/gamedata/def/objects/ships.lua:2`:

```lua
---------- Base (sys_data/gamedata/def/base_defs.lua) ----------
Def.BaseEntity = {
    class     = "BaseEntity",
    in_editor = false,
}

---------- Базовый прототип для всех кораблей (data/gamedata/def/objects/ships.lua) ----------
Def.Ship_Base = {
    class         = "SpaceShip",
    in_editor     = false,
    damageable    = true,
    ship_tier     = 1,
    health        = 1.0, -- здоровье задается через модуль ARMOR
    spawn_timeout = 15,
    ...
}
```

## Механизм наследования `inherit` и системы оверрайдов

### `inherit`

Определения сущностей могут наследовать поля от базового класса через поле
`inherit`. Разрешение наследования выполняется `ai.FixupEntityDefs("Def",
"DefExtension")` в конце `main.lua`. Для корабля (`class == "SpaceShip"`)
поля (например, `health`, `spawn_timeout`, `damageable`) наследуются от
`Ship_Base` / промежуточных баз, если не переопределены в самом корабле.

Пример (`data/gamedata/def/objects/ships.lua:205`):

```lua
Def.Ship_Small = {
    inherit    = "Ship_Base",
    model      = "models/ships/race_1/s/race1_s_t1",
    physics    = { solid_type = solid.model, mass = 500, material = "ShipMetalMk1", },
    ship_class = ai.ShipClass.SMALL,
    signature  = ai.Signature.SMALL,
    ...
}
```

### `DefExtension` / `SpellExtension`

Оверрайды по иерархии имён (разделитель `_`). Структура (`data/gamedata/def/def_extension.lua:79`):

```lua
DefExtension = {
    BlastWave = {
        SM = {
            Helloween = {
                effect = "particles/explosions/big_fire_2",
                sound  = "sound/explosion/rocket_expl",
                ...
            },
        },
        ...
    },
    Plasmagun = { ... },
    Projectile = { ... },
}
```

`ai.FixupEntityDefs` разбивает имя дефа на сегменты по `_` и обходит дерево `DefExtension`,
после чего применяет найденные поля (если они ещё не заданы в дефе).

Пример: `Def.BlastWave_SM_Helloween_Mk1` наследует поля из
`DefExtension.BlastWave.SM.Helloween` (`sound = "sound/explosion/rocket_expl"`).

## Анатомия корабля

Корабли описываются в `data/gamedata/def/objects/ships.lua` (и смежных
файлах объектов). Ключевые поля корабля:

| Поле | Описание |
|------|----------|
| `class` | `"SpaceShip"` |
| `ship_tier` | Тир корабля (`1..5`) |
| `health` / `hull_health` | Здоровье и базовый корпус (итоговые статы модифицируются модулем ARMOR) |
| `weapon_slots` | Количество weapon-слотов |
| `slot_bones` | Привязка слотов к костям модели (`ai.SpaceShipModuleSlot.*`) |
| `default_modules` | Модули по умолчанию (ссылки на определения в `Def`) |
| `default_icon` | Иконка в магазине |
| `ship4bot` / `pve_ship_level` | Признаки кораблей ИИ/ботов и PvE-юнитов/боссов |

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
- табличные экспорты `def/ex/*.lua` задают характеристики орудий, модулей, снарядов,
  взрывов и снаряжения;
- `data/gamedata/spell/spell.lua` и `def/ex/*_spell*.lua` — заклинания.

Пример экспорта оружия (`data/gamedata/def/ex/plasma.lua:6`):

```lua
Def.Weapon_Plasmagun_Basic_T1_Mk1 = {}
Def.Weapon_Plasmagun_Basic_T1_Mk1.ods_export = true
Def.Weapon_Plasmagun_Basic_T1_Mk1.tier = 1
Def.Weapon_Plasmagun_Basic_T1_Mk1.fire_rate = 242
Def.Weapon_Plasmagun_Basic_T1_Mk1.projectile_speed = 584.25
Def.Weapon_Plasmagun_Basic_T1_Mk1.optimal_range = 195
Def.Weapon_Plasmagun_Basic_T1_Mk1.damage_emp = 125.1
Def.Weapon_Plasmagun_Basic_T1_Mk1.DPS = 504.57
```

## Система идентификаторов и тегов

| Файл | Назначение |
|------|------------|
| `data/gamedata/shared/def_ids.lua` | `DefId` — числовые идентификаторы определений |
| `data/gamedata/shared/entity_tags.lua` | Теги сущностей для категоризации |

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
