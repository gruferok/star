--[[
================================================================================
tests/test_01_syntax.lua  (L1 — Syntax & Encoding)
================================================================================
Проверка парсинга всех .lua-файлов игры (data/, sys_data/, cloud/).
Учитываются кодировки UTF-8 и CP1251: файлы читаются как сырые байты
(с удалением UTF-8 BOM), и парсятся loadstring. Ключевые слова Lua — ASCII,
поэтому сырой источник парсится корректно независимо от кодировки.
================================================================================
--]]

local ROOT = "./"

local dirs = { "data/", "sys_data/", "cloud/data/" }
local extensions = ".lua"

local total = 0
local parsed = 0
local failures = {}
local cp1251_files = {}
local utf8_files = {}

-- Быстрая проверка валидности UTF-8 (для статистики кодировок).
local function is_valid_utf8(raw)
    local i = 1
    local len = #raw
    while i <= len do
        local b = raw:byte(i)
        if b < 0x80 then
            i = i + 1
        elseif b >= 0xC0 and b <= 0xDF then
            if i + 1 > len then return false end
            local b2 = raw:byte(i + 1)
            if b2 < 0x80 or b2 > 0xBF then return false end
            i = i + 2
        elseif b >= 0xE0 and b <= 0xEF then
            if i + 2 > len then return false end
            if raw:byte(i + 1) < 0x80 or raw:byte(i + 1) > 0xBF then return false end
            if raw:byte(i + 2) < 0x80 or raw:byte(i + 2) > 0xBF then return false end
            i = i + 3
        elseif b >= 0xF0 and b <= 0xF4 then
            if i + 3 > len then return false end
            for j = 1, 3 do
                local bj = raw:byte(i + j)
                if bj < 0x80 or bj > 0xBF then return false end
            end
            i = i + 4
        else
            return false
        end
    end
    return true
end

local function read_lua(path)
    local f = io.open(path, "rb")
    if not f then return nil end
    local raw = f:read("*a")
    f:close()
    if raw:sub(1, 3) == string.char(239, 187, 191) then raw = raw:sub(4) end
    return raw
end

for _, dir in ipairs(dirs) do
    local pclose = io.popen('find "' .. ROOT .. dir .. '" -type f -name "*.lua" 2>/dev/null')
    if pclose then
        for file in pclose:lines() do
            total = total + 1
            local raw = read_lua(file)
            if raw == nil then
                table.insert(failures, { file = file, err = "read error" })
            else
                if is_valid_utf8(raw) then utf8_files[#utf8_files + 1] = file
                else cp1251_files[#cp1251_files + 1] = file end
                local chunk, err = loadstring(raw, "@" .. file)
                if not chunk then
                    table.insert(failures, { file = file, err = err })
                else
                    parsed = parsed + 1
                end
            end
        end
        pclose:close()
    end
end

case("L1: все .lua файлы парсятся без ошибок", function()
    check(#failures == 0, "ошибки парсинга: " .. #failures)
    for _, f in ipairs(failures) do
        print("  PARSE FAIL: " .. f.file .. " -> " .. f.err)
    end
end)

case("L1: общее количество .lua файлов", function()
    check(total == 924, "ожидалось 924 .lua файла, найдено " .. total)
end)

case("L1: успешно спарсено равно общему количеству", function()
    check(parsed == total, "спарсено " .. parsed .. " из " .. total)
end)

case("L1: кодировки распознаются (UTF-8 и CP1251)", function()
    check(#utf8_files > 0, "нет UTF-8 файлов")
    check(#cp1251_files > 0, "нет CP1251 файлов")
end)

print(string.format("  L1 info: total=%d parsed=%d failures=%d (utf8=%d cp1251=%d)",
    total, parsed, #failures, #utf8_files, #cp1251_files))
