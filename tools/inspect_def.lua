--[[
================================================================================
tools/inspect_def.lua
================================================================================
CLI-утилита навигации по игровым определениям (Def/Spell/GameplayDef/AccountAura)
Star Conflict. Запускается через встроенный LuaJIT:

  ./tools/luajit/luajit tools/inspect_def.lua <команда> [аргументы]

Команды:
  stats                                       сводка по загруженным таблицам
                                                и топ классов Def по числу сущностей
  get <DefName>                               все поля сущности из Def или Spell
                                                (после FixupEntityDefs, с цепочкой inherit)
  search <pattern> [--class=<ClassName>]      поиск определений в Def по подстроке
                                                имени и/или классу
  deps <lua_path>                             дерево вызовов sys.execscript для файла

Требуется: tools/luajit/luajit (собранный бинарник) и tests/harness/engine_mock.lua.
================================================================================
--]]

local mock = require("tests.harness.engine_mock")

local ok, err = mock.load_chain()
if not ok then
    io.stderr:write("Не удалось загрузить цепочку определений: " .. tostring(err) .. "\n")
    os.exit(1)
end

local env = mock.env()
local Def, Spell, GameplayDef, AccountAura = env.Def, env.Spell, env.GameplayDef, env.AccountAura

local function count(t)
    if type(t) ~= "table" then return 0 end
    local n = 0
    for _ in pairs(t) do n = n + 1 end
    return n
end

local function fmt_val(v)
    if v == nil then return "nil" end
    local tp = type(v)
    if tp == "string" then return string.format("%q", v) end
    if tp == "number" or tp == "boolean" then return tostring(v) end
    if tp == "table" then return "{таблица (" .. count(v) .. " ключей)}" end
    return "<" .. tp .. ">"
end

local command = arg and arg[1] or nil

if command == "stats" then
    print("=== Статистика загруженных определений ===")
    print(string.format("Def:        %d записей", count(Def)))
    print(string.format("Spell:      %d записей", count(Spell)))
    print(string.format("GameplayDef: %d записей", count(GameplayDef)))
    print(string.format("AccountAura: %d записей", count(AccountAura)))
    print()
    -- Топ классов Def по числу сущностей.
    local class_counts = {}
    for name, def in pairs(Def) do
        if type(def) == "table" and type(def.class) == "string" then
            class_counts[def.class] = (class_counts[def.class] or 0) + 1
        end
    end
    local classes = {}
    for cls, n in pairs(class_counts) do table.insert(classes, { cls = cls, n = n }) end
    table.sort(classes, function(a, b) return a.n > b.n end)
    print("Топ классов Def по числу сущностей:")
    for i = 1, math.min(15, #classes) do
        print(string.format("  %-28s %d", classes[i].cls, classes[i].n))
    end
    os.exit(0)

elseif command == "get" then
    local name = arg and arg[2]
    if not name then
        io.stderr:write("Использование: luajit tools/inspect_def.lua get <DefName>\n")
        os.exit(1)
    end
    local def = Def[name]
    if not def or type(def) ~= "table" then
        def = Spell[name]
    end
    if not def or type(def) ~= "table" then
        io.stderr:write("Сущность '" .. name .. "' не найдена в Def или Spell\n")
        os.exit(1)
    end
    print("=== " .. name .. " ===")
    print("class: " .. tostring(def.class))
    print("inherit: " .. tostring(def.inherit))
    print()
    -- Поля в алфавитном порядке.
    local keys = {}
    for k in pairs(def) do table.insert(keys, k) end
    table.sort(keys, function(a, b) return tostring(a) < tostring(b) end)
    for _, k in ipairs(keys) do
        if k ~= "class" and k ~= "inherit" then
            print(string.format("  %s = %s", k, fmt_val(def[k])))
        end
    end
    os.exit(0)

elseif command == "search" then
    local pattern = arg and arg[2]
    if not pattern then
        io.stderr:write("Использование: luajit tools/inspect_def.lua search <pattern> [--class=<ClassName>]\n")
        os.exit(1)
    end
    local filter_class = nil
    for i = 3, #arg do
        local a = arg[i]
        local cls = a:match("^%-%-class=(.+)$")
        if cls then filter_class = cls end
    end
    local plain = pattern:gsub("[%p]", function(c) return "%" .. c end)
    local results = {}
    for name, def in pairs(Def) do
        if type(name) == "string" and name:find(plain) then
            if filter_class == nil or (type(def) == "table" and def.class == filter_class) then
                table.insert(results, { name = name, cls = def.class })
            end
        end
    end
    table.sort(results, function(a, b) return a.name < b.name end)
    print("=== Поиск '" .. pattern .. "' в Def" .. (filter_class and " (class=" .. filter_class .. ")" or "") .. " ===")
    print(string.format("Найдено: %d", #results))
    for _, r in ipairs(results) do
        print(string.format("  %-45s class=%s", r.name, tostring(r.cls)))
    end
    os.exit(0)

elseif command == "deps" then
    local path = arg and arg[2]
    if not path then
        io.stderr:write("Использование: luajit tools/inspect_def.lua deps <lua_path>\n")
        os.exit(1)
    end
    local ROOT = "./"
    local function resolve(p)
        for _, c in ipairs({ ROOT .. p, ROOT .. "data/" .. p, ROOT .. "sys_data/" .. p }) do
            local f = io.open(c, "r")
            if f then f:close(); return c end
        end
        return nil
    end
    local function read(p)
        local f = io.open(p, "rb")
        if not f then return nil end
        local r = f:read("*a"); f:close()
        if r:sub(1, 3) == string.char(239, 187, 191) then r = r:sub(4) end
        return r
    end
    local execscript_re = [[sys%.execscript%s*%([^)]*%)]]
    local str_re = "['\"]([^'\"]*)['\"]"
    local visited = {}
    local function show(p, depth)
        local file = resolve(p)
        if not file then
            print(string.rep("  ", depth) .. p .. "  (MISSING)")
            return
        end
        if visited[file] then
            print(string.rep("  ", depth) .. p .. "  (уже загружен, цикл разорван)")
            return
        end
        visited[file] = true
        print(string.rep("  ", depth) .. p)
        local src = read(file)
        if src then
            for call in src:gmatch(execscript_re) do
                for subpath in call:gmatch(str_re) do
                    show(subpath, depth + 1)
                end
            end
        end
    end
    print("=== Дерево sys.execscript для " .. path .. " ===")
    show(path, 0)
    os.exit(0)

else
    io.stderr:write("Неизвестная команда: " .. tostring(command) .. "\n")
    io.stderr:write("Доступные команды: stats, get, search, deps\n")
    os.exit(1)
end
