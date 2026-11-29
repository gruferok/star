--[[
================================================================================
tests/harness/engine_mock.lua
================================================================================
Игровой движковый мок (engine mock) для юнит-тестирования Star Conflict под
LuaJIT 2.1 / Lua 5.1.

Воспроизводит поверхность C++-движка, которой требуют игровые скрипты
(sys_data/gamedata/def/main.lua -> data/gamedata/def/designersdefs.lua и т.д.),
не модифицируя файлы репозитория. Вся логика — в памяти.

Дизайн мока:
  * env.__index возвращает nil для отсутствующих глобалов — корректная семантика
    конструкций `x or y`, `if x then`, `not x` (используются в модах и конфиге).
  * Таблицы Def, Spell, GameplayDef, AccountAura и известные глобальные
    таблицы движка (InfluenceTypeColor, GameStore, MasterServer, cvars и т.д.)
    имеют единую метатаблицу stub_mt: доступ к отсутствующему полю не падает,
    а возвращает стаб. Это verhindert ошибки "attempt to index a nil value".
  * sys.execscript резолвит пути по корням data/ и sys_data/ с защитой от
    циклов (семантика require: файл помечается загруженным до выполнения).
  * ai.FixupEntityDefs разрешает наследование (inherit) и применяет
    DefExtension/SpellExtension.
  * Поддержка кодировок UTF-8 и CP1251 (сырые байты, ключевые слова Lua - ASCII).

Использование:
  local mock = require("tests.harness.engine_mock")
  mock.load_chain()            -- полная цепочка main -> designersdefs
  mock.load_file("gamedata/gameplaysettings.lua")
  local Def = mock.env().Def

Требования: LuaJIT 2.x (рекомендуется) или Lua 5.1.
================================================================================
--]]

local engine_mock = {}

-- Пути к корням игровых данных (относительно корня репозитория).
local ROOT = "./"
local DATA_ROOT = ROOT .. "data/"
local SYS_DATA_ROOT = ROOT .. "sys_data/"
local CLOUD_DATA_ROOT = ROOT .. "cloud/data/"

-- Чтение файла как сырых байт с удалением UTF-8 BOM.
-- Ключевые слова Lua -- ASCII, поэтому сырой источник парсится
-- loadstring независимо от кодировки (UTF-8 или CP1251).
local function read_file(path)
    local f = io.open(path, "rb")
    if not f then return nil end
    local raw = f:read("*a")
    f:close()
    if raw:sub(1, 3) == string.char(239, 187, 191) then raw = raw:sub(4) end
    return raw
end

-- Разрешение пути скрипта: ищет в ROOT, data/, sys_data/, cloud/data/.
local function resolve_path(path)
    local candidates = {
        ROOT .. path,
        DATA_ROOT .. path,
        SYS_DATA_ROOT .. path,
        CLOUD_DATA_ROOT .. path,
    }
    for _, c in ipairs(candidates) do
        local f = io.open(c, "r")
        if f then f:close(); return c end
    end
    return nil
end

-- ---------------------------------------------------------------------------
-- Стабы (stubs). Единая разделяемая метатаблица stub_mt: LuaJIT вызывает
-- __lt/__le только если ОБА операнда имеют ОДИН и тот же объект метатаблицы,
-- поэтому все стабы используют stub_mt -- любые два стаба сравнимы.
-- ---------------------------------------------------------------------------

local stub_mt = {}
stub_mt.__lt = function() return false end
stub_mt.__le = function() return false end
stub_mt.__eq = function(a, b) return rawequal(a, b) end
stub_mt.__tostring = function() return "stub" end
stub_mt.__pairs = function() return function() end end
stub_mt.__ipairs = function() return function() end end
stub_mt.__len = function() return 0 end
stub_mt.__call = function() return nil end
stub_mt.__add = function() return 0 end
stub_mt.__sub = function() return 0 end
stub_mt.__mul = function() return 0 end
stub_mt.__div = function() return 0 end
stub_mt.__unm = function() return 0 end
stub_mt.__mod = function() return 0 end
stub_mt.__concat = function(a, b) return tostring(a) .. tostring(b) end

-- leaf: общий стаб-лист. Любой отсутствующий ключ ведёт к самому себе, что
-- ограничивает глубину цепочки индексирования (нет бесконечной рекурсии).
local leaf = setmetatable({}, stub_mt)

-- new_stub: новый пустой стаб.
local function new_stub()
    return setmetatable({}, stub_mt)
end

-- sub_stub(parent, key): стабильный стаб на ключ. Повторное обращение к
-- одному и тому же ключу возвращает ТОТ ЖЕ стаб (key-consistency), поэтому
-- ai.Gameplay.SPACE_BATTLE ~= ai.Gameplay.CAPTURE_THE_BASE -- ключи GameplayDef
-- не схлопываются.
local sub_cache = setmetatable({}, { __mode = "k" })
local function sub_stub(parent, key)
    local bykey = sub_cache[parent]
    if not bykey then
        bykey = {}
        sub_cache[parent] = bykey
    end
    local s = bykey[key]
    if not s then
        s = setmetatable({}, stub_mt)
        bykey[key] = s
    end
    return s
end
stub_mt.__index = function(t, k)
    if k == nil then return leaf end   -- t[nil] -> leaf, без ошибки
    return sub_stub(t, k)
end

-- ---------------------------------------------------------------------------
-- deepcopy: глубокое копирование с защитой от стабов и циклических ссылок.
-- ---------------------------------------------------------------------------
local function deepcopy(o, seen, depth)
    if type(o) ~= "table" then return o end
    if getmetatable(o) == stub_mt then return o end   -- стаб-заглушка: идентичность
    if seen and seen[o] then return seen[o] end
    depth = (depth or 0) + 1
    if depth > 18 then return leaf end
    local s = seen or {}
    local res = {}; s[o] = res
    for k, v in pairs(o) do res[deepcopy(k, s, depth)] = deepcopy(v, s, depth) end
    return setmetatable(res, deepcopy(getmetatable(o), s, depth))
end

-- ---------------------------------------------------------------------------
-- engineStub(): глобальная таблица движка с stub_mt (доступ к отсутствующему
-- полю не падает).
-- ---------------------------------------------------------------------------
local function engineStub()
    return setmetatable({}, stub_mt)
end

-- ---------------------------------------------------------------------------
-- Конструктор окружения (env), имитирующего глобальное окружение движка.
-- ---------------------------------------------------------------------------

local function build_env()
    local env = {}
    local accessed = {}
    local loadlog = {}
    local exec_done = {}   -- ключ: абсолютный путь файла (защита от циклов)

    -- env.__index возвращает nil для отсутствующих глобалов: корректная
    -- семантика конструкций `x or y`, `if x then`, `not x`.
    setmetatable(env, { __index = function(t, k)
        accessed[k] = (accessed[k] or 0) + 1
        return nil
    end })
    env._G = env
    env._VERSION = "Lua 5.1"
    env.new_stub = new_stub

    -- стандартные библиотеки (кроме _G)
    for k, v in pairs(_G) do
        if k ~= "_G" and (type(v) == "function" or type(v) == "table") then
            rawset(env, k, v)
        end
    end

    -- math tolerant of stub tables (mock enum values are tables, not numbers)
    local real_math = env.math
    for k, v in pairs(real_math) do
        if type(v) == "function" then
            real_math[k] = function(...)
                local a = { ... }
                for i = 1, #a do if type(a[i]) ~= "number" then return 0 end end
                return v(unpack(a))
            end
        end
    end

    -- sys.* -- поверхность системного API движка.
    env.sys = {
        new = deepcopy,
        log = function() end,
        out = function() end,
        logError = function() end,
        concmd = function() end,
        tostring = tostring,
        dumpScriptTable = function() end,
        mergeTable = function(a, b) return b end,
    }
    env.sys.execscript = nil   -- задаётся ниже

    -- ai.* -- энумы и игровая логика ИИ. Стабильные per-key стабы.
    env.ai = setmetatable({}, { __index = function(t, k)
        accessed["ai." .. k] = (accessed["ai." .. k] or 0) + 1
        return sub_stub(t, k)
    end })

    -- ai.FixupEntityDefs(tabName, extName) -- разрешение inherit + DefExtension.
    function env.ai.FixupEntityDefs(tabName, extName)
        local tab = env[tabName]
        local ext = env[extName]
        if type(tab) ~= "table" then return end
        for name, def in pairs(tab) do
            if type(def) == "table" and getmetatable(def) ~= stub_mt then
                local visited = {}
                local function resolve(t)
                    if not t or type(t) ~= "table" or visited[t] then return end
                    visited[t] = true
                    local parentName = rawget(t, "inherit")
                    if type(parentName) == "string" then
                        local parent = tab[parentName]
                        if type(parent) == "table" then
                            resolve(parent)
                            for k, v in pairs(parent) do
                                if rawget(t, k) == nil then rawset(t, k, v) end
                            end
                        end
                    end
                end
                resolve(def)
                if type(ext) == "table" then
                    local segments = {}
                    for seg in name:gsub("_", "\1"):gmatch("[^\1]+") do
                        table.insert(segments, seg)
                    end
                    local node = ext
                    local matched = 0
                    for _, seg in ipairs(segments) do
                        if type(node) == "table" and type(node[seg]) == "table" then
                            node = node[seg]
                            matched = matched + 1
                        else
                            break
                        end
                    end
                    if matched > 0 and type(node) == "table" then
                        for k, v in pairs(node) do
                            if rawget(def, k) == nil then rawset(def, k, v) end
                        end
                    end
                end
            end
        end
    end

    -- sys.execscript(path) -- загрузка с защитой от рекурсивных циклов.
    function env.sys.execscript(path)
        -- Переприменяем stub_mt к Def/Spell/GameplayDef/AccountAura, т.к.
        -- скрипты могут заменить их пустыми таблицами (Def = {}).
        setmetatable(env.Def or {}, stub_mt)
        setmetatable(env.Spell or {}, stub_mt)
        setmetatable(env.GameplayDef or {}, stub_mt)
        setmetatable(env.AccountAura or {}, stub_mt)

        local file = resolve_path(path)
        if not file then
            loadlog[path] = "MISSING"
            return false, "missing: " .. path
        end
        if exec_done[file] then return true end   -- уже загружается/загружен
        local src = read_file(file)
        if not src then
            loadlog[path] = "READERR"
            return false
        end
        local chunk, err = loadstring(src, "=" .. path)
        if not chunk then
            loadlog[path] = "LOADERR: " .. tostring(err)
            return false, err
        end
        exec_done[file] = true   -- до выполнения: разрываем рекурсивные циклы
        local ok, err2 = pcall(function() setfenv(chunk, env); chunk() end)
        if not ok then
            loadlog[path] = "RUNERR: " .. tostring(err2)
            return false, err2
        end
        loadlog[path] = "OK"
        return true
    end

    -- Глобальные таблицы движка, к которым скрипты обращаются по полям.
    -- Имеют stub_mt, поэтому отсутствующее поле возвращает стаб, а не nil.
    env.InfluenceTypeColor = engineStub()
    env.GameStore = engineStub()
    env.MasterServer = engineStub()
    env.cvars = engineStub()

    -- Вызываемые глобальные функции движка (заглушки-ноупы).
    env.MatchMaker_ReconfigureQueues = function() end
env.MatchMaker_SetRewardRates = function() end
env.DedicatedServcerServices_SetLootRules = function() end
env.MatchMaker_SetPveSchedule = function() end
env.DedicatedServerServices_SetupBotPresetForbidden = function() end

    -- UI.* -- стабы интерфейса.
    env.UI = setmetatable({}, { __index = function(t, k)
        accessed["UI." .. k] = (accessed["UI." .. k] or 0) + 1
        return leaf   -- константы и вызовы UI.* возвращают общий стаб (поддерживает __add, __call)
    end })
    env.UI_Wnd = setmetatable({}, { __index = function(t, k)
        accessed["UI_Wnd." .. k] = (accessed["UI_Wnd." .. k] or 0) + 1
        return leaf
    end })

    -- FONT константы (используются в арифметике formatFlags в UI-скриптах)
    env.FONT = setmetatable({}, { __index = function(t, k)
        accessed["FONT." .. k] = (accessed["FONT." .. k] or 0) + 1
        return leaf
    end })

    -- Vec/Quat/Color -- векторные стабы.
    local function vec_mt()
        return {
            __call = function(_, x, y, z) return { x = x or 0, y = y or 0, z = z or 0 } end,
            __index = function() return 0 end,
            __add = function() return new_stub() end,
        }
    end
    env.Vec2 = setmetatable({}, vec_mt())
    env.Vec3 = setmetatable({}, vec_mt())
    env.Quat = setmetatable({}, vec_mt())
    env.Color = setmetatable({}, vec_mt())

    env.profile = setmetatable({}, { __index = function() return nil end })
    env.settings = setmetatable({}, { __index = function() return nil end })
    env.Game_IsClient = true
    env.Game_IsServer = false
    env.GetU64Time = function() return { l = 0 } end
    env.pairsSorted = function(t) return pairs(type(t) == "table" and t or {}) end
    env.IsAppInPrepareSharedDataMode = function() return new_stub() end

    env.solid = { model = 1 }
    env.localize = function(s) return s end

    -- Def/Spell/GameplayDef/AccountAura с stub_mt (доступ к отсутствующему
    -- дефу не падает; pairs считает только реальные ключи).
    env.Def = setmetatable(env.Def or {}, stub_mt)
    env.Spell = setmetatable(env.Spell or {}, stub_mt)
    env.GameplayDef = setmetatable(env.GameplayDef or {}, stub_mt)
    env.AccountAura = setmetatable(env.AccountAura or {}, stub_mt)

    return env, { accessed = accessed, loadlog = loadlog, exec_done = exec_done }
end

-- ---------------------------------------------------------------------------
-- Публичный API модуля
-- ---------------------------------------------------------------------------

local current_env, current_stats = build_env()

function engine_mock.env() return current_env end
function engine_mock.stats() return current_stats end

function engine_mock.reset()
    current_env, current_stats = build_env()
end

function engine_mock.load_file(path)
    return current_env.sys.execscript(path)
end

function engine_mock.load_chain()
    local ok, err = current_env.sys.execscript("sys_data/gamedata/def/main.lua")
    return ok, err
end

function engine_mock.count(t)
    if type(t) ~= "table" then return 0 end
    local n = 0
    for _ in pairs(t) do n = n + 1 end
    return n
end

return engine_mock
