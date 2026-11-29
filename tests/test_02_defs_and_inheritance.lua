--[[
================================================================================
tests/test_02_defs_and_inheritance.lua  (L2 — Def Graph & Data Integrity)
================================================================================
Проверка полной загрузки main.lua -> designersdefs.lua, работы
ai.FixupEntityDefs (наследование + DefExtension), ссылочной целостности
кораблей/модулей, процедурной генерации модулей и def_ids.lua.
================================================================================
--]]

local mock = require("tests.harness.engine_mock")

local ok, err = mock.load_chain()
local env = mock.env()
local Def, Spell, GameplayDef, AccountAura = env.Def, env.Spell, env.GameplayDef, env.AccountAura

case("L2: полная загрузка цепочки main.lua -> designersdefs.lua", function()
    check(ok == true, "загрузка цепочки не удалась: " .. tostring(err))
end)

case("L2: Def содержит больше 25000 записей", function()
    check(mock.count(Def) > 25000, "Def keys = " .. mock.count(Def))
end)

case("L2: Spell содержит больше 7000 записей", function()
    check(mock.count(Spell) > 7000, "Spell keys = " .. mock.count(Spell))
end)

case("L2: GameplayDef содержит не менее 30 записей", function()
    check(mock.count(GameplayDef) >= 30, "GameplayDef keys = " .. mock.count(GameplayDef))
end)

case("L2: AccountAura содержит больше 350 записей", function()
    check(mock.count(AccountAura) > 350, "AccountAura keys = " .. mock.count(AccountAura))
end)

-- ai.FixupEntityDefs: корабли (class == "SpaceShip") наследуют поля от базовых классов.
local ship_count = 0
local inherited_ok = 0
for name, def in pairs(Def) do
    if type(def) == "table" and def.class == "SpaceShip" then
        ship_count = ship_count + 1
        -- после FixupEntityDefs поле health должно быть унаследовано от Ship_Base
        -- (если не переопределено в самом корабле)
        if def.health ~= nil or def.spawn_timeout ~= nil or def.damageable ~= nil then
            inherited_ok = inherited_ok + 1
        end
    end
end

case("L2: есть корабли SpaceShip с унаследованными полями (FixupEntityDefs)", function()
    check(ship_count > 0, "кораблей SpaceShip не найдено")
    check(inherited_ok > 0, "короблей с унаследованными полями: " .. inherited_ok .. " из " .. ship_count)
end)

-- Ссылочная целостность: default_modules ссылаются на существующие дефы в Def.
local ref_checked = 0
local ref_bad = 0
for name, def in pairs(Def) do
    if type(def) == "table" and type(def.default_modules) == "table" then
        for _, modName in pairs(def.default_modules) do
            ref_checked = ref_checked + 1
            if type(modName) == "string" and Def[modName] == nil then
                ref_bad = ref_bad + 1
            end
        end
    end
end

case("L2: default_modules ссылаются на существующие определения в Def", function()
    check(ref_bad == 0, "битых ссылок: " .. ref_bad .. " из " .. ref_checked)
end)

-- Процедурно сгенерированные модули (def/ex/*.lua экспорты, modules_*.lua).
-- Экспорты из def/ex/ записываются в Def (например Weapon_*, Module_* и т.д.)
local ex_prefix_count = 0
for name, def in pairs(Def) do
    if type(name) == "string" and (name:find("^Weapon_") or name:find("^Module_") or name:find("^Projectile_")) then
        ex_prefix_count = ex_prefix_count + 1
    end
end

case("L2: процедурно сгенерированные модули присутствуют в Def", function()
    check(ex_prefix_count > 100, "префиксов оружия/модулей/снарядов: " .. ex_prefix_count)
end)

-- def_ids.lua: DefId заполнена валидными числовыми ID.
local def_ids_ok = true
local def_ids_count = 0
if type(env.DefId) == "table" then
    for k, v in pairs(env.DefId) do
        def_ids_count = def_ids_count + 1
        if type(v) ~= "number" then def_ids_ok = false end
    end
end

case("L2: def_ids.lua (DefId) загружена как таблица", function()
    check(type(env.DefId) == "table", "DefId не таблица")
    check(def_ids_ok, "есть нечисловые ID в DefId (записей: " .. def_ids_count .. ")")
end)

-- Проверка DefExtension применена (например BlastWave-эффекты имеют sound/effect).
local ext_applied = 0
for name, def in pairs(Def) do
    if type(def) == "table" and def.effect ~= nil then
        ext_applied = ext_applied + 1
    end
end

case("L2: DefExtension оверрайды применены (дефы с effect)", function()
    check(ext_applied > 0, "дефов с effect после FixupEntityDefs: " .. ext_applied)
end)

print(string.format("  L2 info: Def=%d Spell=%d GameplayDef=%d AccountAura=%d ships=%d ref_checked=%d",
    mock.count(Def), mock.count(Spell), mock.count(GameplayDef), mock.count(AccountAura),
    ship_count, ref_checked))
