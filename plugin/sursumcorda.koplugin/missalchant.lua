--[[ Chant choices for a Mass, and the prepared copy of the EPUB with chant in it. ]]
local Data = require("missaldata")
local lfs = require("libs/libkoreader-lfs")
local logger = require("logger")
local util = require("util")
local _ = require("gettext")
local T = require("ffi/util").template

local str, tbl = Data.str, Data.tbl
local Chant = { KEEP = 6 }

local mixer
function Chant.index()
    if mixer == nil then
        local ok, mod = pcall(require, "chantmix")
        if not ok then logger.info("Missal: no chantmix module:", mod) end
        mixer = ok and type(mod) == "table" and type(mod.compose) == "function" and mod or false
    end
    return mixer and Data:index("chant") or nil
end

function Chant.available() return Chant.index() ~= nil end

function Chant.suggested(date, id)
    local index = Chant.index()
    return index and tbl(tbl(tbl(index.days)[date])[id]) or {}
end

local function byId(list, id)
    for __, x in ipairs(tbl(list)) do
        if x.id == id then return x end
    end
end

--- What will be used: the user's choice for that Mass, else the books' suggestion.
-- "none" as a setting or credo means: text only.
function Chant.current(settings, date, id)
    local index = Chant.index()
    if not index then return end
    local sug = Chant.suggested(date, id)
    local mine = tbl(tbl(settings:readSetting("chant_choice"))[date .. "/" .. id])
    local c = { setting = mine.setting or str(sug.setting), credo = mine.credo or str(sug.credo) }
    c.setting_entry = byId(index.settings, c.setting)
    c.credo_entry = byId(index.credos, c.credo)
    c.setting_suggested = c.setting == str(sug.setting)
    c.credo_suggested = c.credo == str(sug.credo)
    return c
end

function Chant.choose(settings, date, id, what, value)
    local all = tbl(settings:readSetting("chant_choice"))
    local key = date .. "/" .. id
    all[key] = tbl(all[key])
    all[key][what] = value
    -- forget choices for days long past
    local limit = os.date("%Y-%m-%d", os.time() - 60 * 86400)
    for k in pairs(all) do
        if k:match("^%d%d%d%d%-") and k < limit and k ~= key then all[k] = nil end
    end
    settings:saveSetting("chant_choice", all)
    settings:flush()
end

function Chant.label(entry, id, suggested, kind)
    if not entry then return id == "none" and _("none") or kind end
    local label = str(entry.label) or tostring(entry.id)
    return suggested and T(_("%1 (suggested)"), label) or label
end

local function slots(index, c, sug)
    local out = {}
    local function put(slot, frag)
        if str(frag) and tbl(index.fragments)[frag] then out[slot] = frag end
    end
    for slot, frag in pairs(tbl(sug.propers)) do put(slot, frag) end
    put("asperges", sug.asperges)
    for slot, frag in pairs(tbl(c.setting_entry and c.setting_entry.parts)) do put(slot, frag) end
    if c.credo_entry then put("credo", c.credo_entry.fragment) end
    return out
end

--- Relative path of the EPUB with chant, or nil (then the plain text is opened).
function Chant.prepare(settings, date, id, base)
    local index = Chant.index()
    if not index then return end
    local c = Chant.current(settings, date, id)
    local picks = slots(index, c, Chant.suggested(date, id))
    if next(picks) == nil then return end
    local dir = Data:dir()
    local folder = dir .. "/cache/chant"
    local name = string.format("%s-%s-%s-%s.epub", date, id, c.setting or "0", c.credo or "0"):gsub("[^%w%.%-]", "_")
    local out = folder .. "/" .. name
    local made = lfs.attributes(out, "modification")
    local base_time = lfs.attributes(dir .. "/" .. base, "modification") or 0
    local index_time = lfs.attributes(dir .. "/index/chant.json", "modification") or 0
    if made and made >= base_time and made >= index_time and Data:usable("cache/chant/" .. name) then
        return "cache/chant/" .. name
    end
    util.makePath(folder)
    local ok, res, err = pcall(mixer.compose, dir .. "/" .. base, out, picks, index, dir)
    if not (ok and res) or not Data:usable("cache/chant/" .. name) then
        logger.warn("Missal: no chant for", base, ok and err or res)
        os.remove(out)
        return
    end
    Chant.prune(folder)
    return "cache/chant/" .. name
end

function Chant.prune(folder)
    local files = {}
    for f in lfs.dir(folder) do
        if f:sub(-5) == ".epub" then
            table.insert(files, { path = folder .. "/" .. f, time = lfs.attributes(folder .. "/" .. f, "modification") or 0 })
        end
    end
    table.sort(files, function(a, b) return a.time > b.time end)
    for i = Chant.KEEP + 1, #files do os.remove(files[i].path) end
end

return Chant
