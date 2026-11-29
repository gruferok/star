--[[
================================================================================
tests/run_all.lua
================================================================================
Лёгкий раннер юнит-тестов Star Conflict на Lua.

Запуск:
  ./tools/luajit/luajit tests/run_all.lua [фильтр_теста]

Все тесты L1-L4 запускаются без аргументов. С фильтром — только подходящие по
имени файлы.

Возвращает код выхода 0 при всех пройденных тестах, ненулевой — при ошибках.
================================================================================
--]]

local mock = require("tests.harness.engine_mock")

local test_files = {
    "tests/test_01_syntax.lua",       -- L1: Syntax & Encoding
    "tests/test_02_defs_and_inheritance.lua", -- L2: Def Graph & Data Integrity
    "tests/test_03_server_and_mm.lua",        -- L3: Server & Matchmaking Configs
    "tests/test_04_mods_and_gameplay.lua",    -- L4: Gameplay Settings & Mod Overrides
}

local results = { passed = 0, failed = 0, errors = {} }

-- Регистрация одного теста (вызывается из тестовых файлов).
local function case(name, fn)
    local ok, err = pcall(fn)
    if ok then
        results.passed = results.passed + 1
    else
        results.failed = results.failed + 1
        table.insert(results.errors, { name = name, err = tostring(err) })
    end
end

-- Проверка внутри теста.
local function check(cond, msg)
    if not cond then error(msg or "assertion failed") end
end

-- Окружение для тестовых файлов: стандартные библиотеки + case/check.
local test_env = setmetatable({}, { __index = function(t, k)
    if k == "case" then return case end
    if k == "check" then return check end
    return _G[k]
end })

local filter = arg and arg[1] or nil

print("=== Star Conflict Unit Test Runner (LuaJIT) ===")
print("Engine mock: tests/harness/engine_mock.lua")
if filter then print("Filter: " .. filter) end
print()

local any_file_failed = false
for _, tf in ipairs(test_files) do
    if filter and not tf:find(filter, 1, true) then
        print(string.format("SKIP  %s (filtered out)", tf))
    else
        local chunk, err = loadfile(tf)
        if not chunk then
            print(string.format("ERROR %s: %s", tf, err))
            any_file_failed = true
        else
            setfenv(chunk, test_env)
            local ok, err2 = pcall(chunk)
            if not ok then
                print(string.format("ERROR %s: %s", tf, err2))
                any_file_failed = true
            end
        end
    end
end

print()
print("================ RESULTS ================")
print(string.format("Passed: %d   Failed: %d", results.passed, results.failed))
if #results.errors > 0 then
    print()
    print("--- Failures ---")
    for _, e in ipairs(results.errors) do
        print(string.format("  [%s] %s", e.name, e.err))
    end
end

local ok = (results.failed == 0) and not any_file_failed
print(ok and "ALL TESTS PASSED" or "TESTS FAILED")
print("=========================================")

os.exit(ok and 0 or 1)
