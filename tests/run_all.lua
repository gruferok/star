--[[
================================================================================
tests/run_all.lua — Star Conflict Unit Test Runner (Lua)
================================================================================
Проверяет синтаксис всех ключевых .lua файлов и запускает юнит-тесты L4.

Запуск:
  ./tools/luajit/luajit tests/run_all.lua
  или (если LuaJIT недоступен): python3 tests/run_all.py
================================================================================
--]]

local mock = require("tests.harness.engine_mock")

local test_files = {
    "tests/test_01_syntax.lua",
    "tests/test_02_defs_and_inheritance.lua",
    "tests/test_03_server_and_mm.lua",
    "tests/test_04_mods_and_gameplay.lua",
}

local results = { passed = 0, failed = 0, errors = {} }

local function case(name, fn)
    local ok, err = pcall(fn)
    if ok then
        results.passed = results.passed + 1
    else
        results.failed = results.failed + 1
        table.insert(results.errors, { name = name, err = tostring(err) })
    end
end

local function check(cond, msg)
    if not cond then error(msg or "assertion failed") end
end

local test_env = setmetatable({}, { __index = function(t, k)
    if k == "case" then return case end
    if k == "check" then return check end
    return _G[k]
end })

for _, tf in ipairs(test_files) do
    local chunk, err = loadfile(tf)
    if not chunk then
        print(string.format("ERROR %s: %s", tf, err))
    else
        setfenv(chunk, test_env)
        local ok, err2 = pcall(chunk)
        if not ok then
            print(string.format("ERROR %s: %s", tf, err2))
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

local ok = (results.failed == 0)
print(ok and "ALL TESTS PASSED" or "TESTS FAILED")
print("=========================================")

os.exit(ok and 0 or 1)
