--[[ Finds the data folder; loads the JSON indexes on demand and forgets them on request. ]]
local DataStorage = require("datastorage")
local Logic = require("missallogic")
local ffiUtil = require("ffi/util")
local lfs = require("libs/libkoreader-lfs")
local logger = require("logger")

local Data = {
    settings = nil, -- LuaSettings, set by main.lua
    cache = {},
    errors = {},
    times = {},
}

local function isDir(path) return lfs.attributes(path, "mode") == "directory" end
local function isFile(path) return lfs.attributes(path, "mode") == "file" end

function Data:dir()
    if self._dir and isDir(self._dir) then return self._dir end
    local candidates = {
        self.settings and self.settings:readSetting("missal_dir") or false,
        "/mnt/us/missal",
        DataStorage:getFullDataDir() .. "/missal",
    }
    self._dir, self._real = nil, nil
    for __, path in ipairs(candidates) do
        if path and isDir(path .. "/index") then
            self._dir = (path:gsub("/+$", ""))
            self._real = ffiUtil.realpath(self._dir)
            break
        end
    end
    return self._dir
end

function Data:reset()
    self._dir, self._real = nil, nil
    self:release()
end

function Data:release()
    self.cache = {}
    self.errors = {}
    self.times = {}
end

--- True for the generated texts only; the user's own devotionals are ordinary books.
function Data:owns(file)
    if type(file) ~= "string" or not self:dir() then return false end
    for __, root in ipairs{ self._dir, self._real } do
        if file:sub(1, #root + 1) == root .. "/" then
            return file:sub(#root + 2, #root + 16) ~= "my-devotionals/"
        end
    end
    return false
end

function Data:path(rel)
    local dir = self:dir()
    -- index files are data: never let a path climb out of the folder
    if not dir or type(rel) ~= "string" or rel == "" or rel:sub(1, 1) == "/" or rel:find("%.%.") then return end
    return dir .. "/" .. rel
end

--- Absolute path if the file is there and looks like an EPUB.
-- (crengine would offer to exit KOReader on a damaged one.)
function Data:usable(rel)
    local path = self:path(rel)
    if not path or not isFile(path) then return end
    if path:lower():sub(-5) == ".epub" then
        local f = io.open(path, "rb")
        if not f then return end
        local magic = f:read(4)
        local size = f:seek("end")
        local tail
        if size and size > 22 then
            f:seek("set", math.max(0, size - 1024))
            tail = f:read("*a")
        end
        f:close()
        if magic ~= "PK\3\4" or not tail or not tail:find("PK\5\6", 1, true) then return nil, "damaged" end
    end
    return path
end

--- name: "mass", "hours", "prayers", "devotionals", "chant". Returns table or nil, error kind.
function Data:index(name)
    local path = self:path("index/" .. name .. ".json")
    -- a folder copied over USB meanwhile is noticed by its date
    local time = path and lfs.attributes(path, "modification")
    if time ~= self.times[name] then
        self.cache[name], self.errors[name], self.times[name] = nil, nil, time
    end
    if self.cache[name] then return self.cache[name] end
    if self.errors[name] then return nil, self.errors[name] end
    if not path or not isFile(path) then
        self.errors[name] = "missing"
        return nil, "missing"
    end
    local ok, data, err = pcall(require("rapidjson").load, path)
    if not ok or type(data) ~= "table" then
        logger.warn("Missal: cannot read", path, ok and err or data)
        self.errors[name] = "damaged"
        return nil, "damaged"
    end
    self.cache[name] = data
    return data
end

local function tbl(t) return type(t) == "table" and t or {} end
local function str(s) return type(s) == "string" and s ~= "" and s or nil end
Data.tbl, Data.str = tbl, str

function Data:massDay(date)
    local index, err = self:index("mass")
    if not index then return nil, err end
    local day = tbl(index.days)[date]
    if type(day) ~= "table" then return nil, "range", index.from, index.to end
    return day
end

function Data:extras()
    local index = self:index("mass")
    return index and tbl(index.extras) or {}
end

function Data:hourList()
    local index, err = self:index("hours")
    if not index then return {}, err end
    return tbl(index.hours)
end

function Data:hourFile(date, id)
    local index = self:index("hours")
    local day = index and tbl(index.days)[date]
    return type(day) == "table" and str(tbl(day.files)[id]) or nil
end

function Data:hourDay(date)
    local index = self:index("hours")
    local day = index and tbl(index.days)[date]
    return type(day) == "table" and day or nil
end

function Data:prayers()
    local index, err = self:index("prayers")
    if not index then return {}, err end
    return tbl(index.prayers)
end

function Data:prayer(id)
    local index = self:index("prayers")
    if not index then return end
    if not index._by_id then
        index._by_id = {}
        for __, p in ipairs(tbl(index.prayers)) do
            if type(p) == "table" and p.id then index._by_id[p.id] = p end
        end
    end
    return index._by_id[id]
end

--- Devotionals that have something for this date: { {dev=, entry=} ... }
function Data:devotionals(date)
    local index = self:index("devotionals")
    local out = {}
    for __, dev in ipairs(index and tbl(index.devotionals) or {}) do
        local entry = Logic.devotionalEntry(dev, date)
        if type(entry) == "table" and str(entry.file) then
            table.insert(out, { dev = dev, entry = entry })
        end
    end
    return out
end

--- The user's own books: { {label=, path=} ... }
function Data:myDevotionals()
    local out = {}
    local dir = self:path("my-devotionals")
    if not dir then return out, nil end
    local DocumentRegistry = require("document/documentregistry")
    local function scan(path, prefix, depth)
        if not isDir(path) then return end
        for name in lfs.dir(path) do
            if name:sub(1, 1) ~= "." and #out < 500 then
                local full = path .. "/" .. name
                if isDir(full) then
                    if depth < 3 and name:sub(-4) ~= ".sdr" then scan(full, prefix .. name .. " / ", depth + 1) end
                elseif DocumentRegistry:hasProvider(full) then
                    table.insert(out, { label = prefix .. name:gsub("%.[^.]+$", ""):gsub("_", " "), path = full })
                end
            end
        end
    end
    pcall(scan, dir, "", 1)
    table.sort(out, function(a, b) return a.label:lower() < b.label:lower() end)
    return out, dir
end

-- Rosary: today's guide if there is one, and everything tagged as rosary
function Data:rosary(mystery)
    local list, today = {}, nil
    for __, p in ipairs(self:prayers()) do
        local is_rosary = p.category == "rosary"
        for __, tag in ipairs(tbl(p.tags)) do
            if tag == "rosary" or tag == "mysteries" then is_rosary = true end
        end
        if is_rosary then
            table.insert(list, p)
            local id = tostring(p.id)
            if mystery and not today and (id:find(mystery, 1, true) or tostring(p.title):lower():find(mystery, 1, true)) then
                today = p
            end
        end
    end
    return today, list
end

return Data
