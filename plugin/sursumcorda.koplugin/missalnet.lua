--[[ Saving the new Mass readings: on request, 14 days ahead, and a quiet top-up when Wi-Fi is on. ]]
local Data = require("missaldata")
local Logic = require("missallogic")
local NetworkMgr = require("ui/network/manager")
local UI = require("missalui")
local UIManager = require("ui/uimanager")
local ffiUtil = require("ffi/util")
local logger = require("logger")
local _ = require("gettext")
local T = ffiUtil.template

local Net = {
    AHEAD = 14,
    RETRY = 3600, -- after a failed quiet top-up, leave it alone for an hour
    last_failure = 0,
    pid = nil,
}

local NewMass
function Net.module()
    if NewMass == nil then
        local ok, mod = pcall(require, "newmass")
        if not ok then logger.info("Missal: no newmass module:", mod) end
        NewMass = ok and type(mod) == "table" and mod or false
    end
    return NewMass or nil
end

--- Saved files for a date: { {label=, path=} ... }
function Net.list(date)
    local mod, dir = Net.module(), Data:dir()
    if not mod or not dir then return {} end
    local ok, list = pcall(mod.list, dir, date)
    if not ok then
        logger.warn("Missal: newmass.list:", list)
        return {}
    end
    local out = {}
    for __, m in ipairs(type(list) == "table" and list or {}) do
        local file = type(m) == "table" and Data.str(m.file)
        if file then
            if file:sub(1, #dir + 1) == dir .. "/" then file = file:sub(#dir + 2) end
            table.insert(out, { label = Data.str(m.label) or _("Mass readings"), file = file })
        end
    end
    return out
end

local function fetchOne(date)
    local ok, res, err, kind = pcall(Net.module().fetch, Data:dir(), date)
    if not ok then
        logger.warn("Missal: newmass.fetch:", res)
        return nil, _("Something went wrong while reading the page.")
    end
    return res, err, kind
end

-- No use trying the next date after one of these.
local STOP = { offline = true, blocked = true, disk = true }

--- Go online if needed (asking first, as KOReader is set to), fetch one date, then callback(list).
function Net.fetch(date, callback)
    if not Net.module() then return UI.message(_("The part that gets the new Mass readings is not installed.")) end
    NetworkMgr:runWhenConnected(function()
        local wait = UI.message(_("Getting the readings…"))
        UIManager:forceRePaint()
        UIManager:tickAfterNext(function()
            local ok, err = fetchOne(date)
            UIManager:close(wait)
            local list = Net.list(date) -- even after an error: some of the day's Masses may be saved
            if #list > 0 then
                callback(list)
                if not ok and err then UI.message(err, 5) end
            else
                UI.message(T(_("Could not get the readings for this day.\n\n%1"), err or _("The page may not be published yet.")))
            end
        end)
    end)
end

function Net.saveAhead(from, days, callback)
    if not Net.module() then return UI.message(_("The part that gets the new Mass readings is not installed.")) end
    local missing = {}
    for i = 0, days - 1 do
        local d = Logic.addDays(from, i)
        if #Net.list(d) == 0 then table.insert(missing, d) end
    end
    if #missing == 0 then
        return UI.message(T(_("The next %1 days are already saved."), days), 3)
    end
    NetworkMgr:runWhenConnected(function()
        local Trapper = require("ui/trapper")
        Trapper:wrap(function()
            local saved, last_err = 0, nil
            for i, d in ipairs(missing) do
                if not Trapper:info(T(_("Saving the readings: %1 of %2\n\nTap to stop."), i, #missing)) then break end
                local ok, err, kind = fetchOne(d)
                if ok then saved = saved + 1 else last_err = err or _("not available yet") end
                if STOP[kind] or not ok and saved == 0 and i >= 2 then break end -- no use going on
            end
            Trapper:clear()
            local text = T(_("Saved %1 of %2 days."), saved, #missing)
            if last_err then text = text .. "\n\n" .. T(_("Some could not be saved: %1"), last_err) end
            UI.message(text)
            if callback then callback() end
        end)
    end)
end

--- Fill in missing days in a child process, one date per step, only if already connected.
-- `alive()` says whether to go on; `on_saved(date)` runs after each success.
function Net.topUp(from, alive, on_saved)
    if Net.pid or not Net.module() or not Data:dir() then return end
    if os.time() - Net.last_failure < Net.RETRY then return end
    if not NetworkMgr:isWifiOn() or not NetworkMgr:isConnected() then return end

    local offset = 0
    local step
    local function nextDate()
        while offset < Net.AHEAD do
            local d = Logic.addDays(from, offset)
            offset = offset + 1
            if #Net.list(d) == 0 then return d end
        end
    end
    step = function()
        if Net.pid or not alive() or not NetworkMgr:isConnected() then return end
        local date = nextDate()
        if not date then
            -- everything is there: a good moment to drop what is long past
            if Net.module().cleanup then
                pcall(Net.module().cleanup, Data:dir(), Logic.addDays(from, -7))
            end
            return
        end
        local dir = Data:dir()
        local pid = ffiUtil.runInSubProcess(function()
            pcall(Net.module().fetch, dir, date)
        end)
        if not pid then return end
        Net.pid = pid
        local waited = 0
        local poll
        poll = function()
            if not ffiUtil.isSubProcessDone(pid) then
                waited = waited + 2
                if waited > 90 then ffiUtil.terminateSubProcess(pid) end
                if waited < 100 then return UIManager:scheduleIn(2, poll) end
            end
            Net.pid = nil
            if #Net.list(date) == 0 then
                logger.info("Missal: quiet top-up stopped at", date)
                Net.last_failure = os.time()
                return
            end
            if on_saved then on_saved(date) end
            UIManager:scheduleIn(12, step) -- go easy on the site
        end
        UIManager:scheduleIn(2, poll)
    end
    UIManager:scheduleIn(4, step)
end

return Net
