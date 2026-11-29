--[[
================================================================================
tests/test_03_server_and_mm.lua  (L3 — Server & Matchmaking Configs)
================================================================================
Проверка cloud/data/default_platform_config.lua в изолированном окружении:
загрузка, функция InstantiateQueryTemplate и генерация очередей,
вызов ConfigureMatchmaker()/ConfigureHub()/ConfigureDediServer() и ключевые
cvars (описаны в docs/matchmaking.md).
================================================================================
--]]

local mock = require("tests.harness.engine_mock")

-- изолированное окружение для серверного конфига
mock.reset()
local ok, err = mock.load_file("cloud/data/default_platform_config.lua")
local env = mock.env()

case("L3: загрузка cloud/data/default_platform_config.lua", function()
    check(ok == true, "загрузка не удалась: " .. tostring(err))
end)

case("L3: cvars определены (mm_botsCount, store_allowAllItemsForBying)", function()
    local cvars = env.cvars
    check(type(cvars) == "table", "cvars не таблица")
    check(type(cvars.mm_botsCount) ~= "nil", "cvars.mm_botsCount отсутствует")
    check(type(cvars.store_allowAllItemsForBying) ~= "nil", "cvars.store_allowAllItemsForBying отсутствует")
end)

-- Тест функции InstantiateQueryTemplate: собирает очередь из шаблона.
case("L3: InstantiateQueryTemplate генерирует запись очереди", function()
    local InstantiateQueueTemplate = env.InstantiateQueueTemplate
    check(type(InstantiateQueueTemplate) == "function", "InstantiateQueueTemplate не функция")
    local template = {
        maxPlayers = 24,
        query = {
            ["mmParams.arcade"] = 1,
            mmRank = { ["$gte"] = 1, ["$lte"] = 15 },
            mmValue = { ["$gte"] = 0, ["$lt"] = 100 },
        },
        special = { botsCount = 11, arcade = 1 },
    }
    local instance = InstantiateQueueTemplate(template, 5, 12, 1, 10, 100, 500)
    check(type(instance) == "table", "InstantiateQueryTemplate не вернул таблицу")
    check(instance.maxPlayers == 24, "maxPlayers не скопировался")
    check(instance.query.mmRank["$gte"] == 5, "mmRank $gte не обновлён: " .. tostring(instance.query.mmRank["$gte"]))
    check(instance.query.mmRank["$lte"] == 12, "mmRank $lte не обновлён: " .. tostring(instance.query.mmRank["$lte"]))
    check(instance.query.mmValue["$gte"] == 100, "mmValue $gte не обновлён")
    check(instance.query.mmValue["$lt"] == 500, "mmValue $lt не обновлён")
end)

-- Вызов ConfigureMatchmaker заполняет queuesConfigLo / queuesConfig (локально в
-- функции, поэтому проверяем, что функция отрабатывает без ошибок и cvars MM
-- остаются доступны).
case("L3: ConfigureMatchmaker() отрабатывает без ошибок", function()
    local ConfigureMatchmaker = env.ConfigureMatchmaker
    check(type(ConfigureMatchmaker) == "function", "ConfigureMatchmaker не функция")
    local ok2, err2 = pcall(ConfigureMatchmaker)
    check(ok2, "ConfigureMatchmaker упал: " .. tostring(err2))
end)

case("L3: ConfigureHub() отрабатывает без ошибок", function()
    local ConfigureHub = env.ConfigureHub
    check(type(ConfigureHub) == "function", "ConfigureHub не функция")
    local ok2, err2 = pcall(ConfigureHub)
    check(ok2, "ConfigureHub упал: " .. tostring(err2))
end)

case("L3: ConfigureDediServer() отрабатывает без ошибок", function()
    local ConfigureDediServer = env.ConfigureDediServer
    check(type(ConfigureDediServer) == "function", "ConfigureDediServer не функция")
    local ok2, err2 = pcall(ConfigureDediServer)
    check(ok2, "ConfigureDediServer упал: " .. tostring(err2))
end)

-- Ключевые cvars матчамера, описанные в docs/matchmaking.md.
case("L3: ключевые cvars матчамера", function()
    local cvars = env.cvars
    local keys = { "mm_botsCount", "mm_enablePveRaids", "mm_defaultGameplay",
                   "mm_rankMin", "mm_rankMax", "lb_avgTimeMinClamp",
                   "rate_exp", "rate_cred" }
    local missing = {}
    for _, k in ipairs(keys) do
        if cvars[k] == nil then missing[#missing + 1] = k end
    end
    check(#missing == 0, "отсутствуют cvars: " .. table.concat(missing, ", "))
end)

print(string.format("  L3 info: default_platform_config.lua loaded=%s cvars_count=%d",
    tostring(ok), mock.count(env.cvars or {})))
