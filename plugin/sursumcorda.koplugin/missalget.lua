--[[ Downloading the texts, and each new year's calendar, from the project's release page.

Only when the user asks. A release holds manifest.json and a few zip files ("packs"):
  { "schema":1, "app":"1.0.0", "page":"https://..", "from":"..", "to":"..",
    "packs":[ {"id":"calendar","label":"..","file":"..zip","size":bytes,"files":n,"sha256":".."} ] }
A pack is fetched and unpacked by a child process, so the screen stays alive; a broken download goes on where it
stopped. Indexes are put in place last: until then the old ones stay in use. What is installed is in missal/packs.json. ]]
local DataStorage = require("datastorage")
local Data = require("missaldata")
local NetworkMgr = require("ui/network/manager")
local UI = require("missalui")
local UIManager = require("ui/uimanager")
local ffiUtil = require("ffi/util")
local lfs = require("libs/libkoreader-lfs")
local logger = require("logger")
local util = require("util")
local _ = require("gettext")
local T = ffiUtil.template

local Get = {
    VERSION = "1.0.0", -- same as in _meta.lua
    URL = "https://github.com/aaronhawkey/sursumcorda.koplugin/releases/latest/download/",
    CLUSTER = 32 * 1024, -- space a small file takes on a FAT drive, at worst
    REMIND = 45,         -- days before the end of the calendar
    pid = nil,
}

local FOLDERS = { mass = true, hours = true, prayers = true, devotionals = true, chant = true, index = true, licences = true }
local KINDS = { epub = true, png = true, json = true, txt = true }

--- Names inside a pack are data from outside: only our own kinds of file, in our own folders.
function Get.safeName(name)
    if type(name) ~= "string" or #name > 200 or name:find("..", 1, true) or name:find("[^%w%-_/%.]") or name:find("//", 1, true) then return false end
    local top, rest = name:match("^(%l+)/(.+)$")
    return top ~= nil and FOLDERS[top] == true and KINDS[rest:match("%.(%l+)$") or ""] == true
end

--- Refuse a manifest that is not what we expect. Returns it, or nil.
function Get.checkManifest(m)
    if type(m) ~= "table" or m.schema ~= 1 or type(m.packs) ~= "table" or #m.packs == 0 then return end
    for __, p in ipairs(m.packs) do
        if type(p) ~= "table" or type(p.id) ~= "string" or not p.id:find("^%l+$") or type(p.file) ~= "string" or not p.file:find("^[%w%-_][%w%-_%.]*%.zip$")
            or type(p.size) ~= "number" or p.size <= 0 or type(p.files) ~= "number"
            or type(p.sha256) ~= "string" or #p.sha256 ~= 64 or p.sha256:find("[^%da-f]") then return end
    end
    return m
end

function Get.dir() return Data:dir() or DataStorage:getFullDataDir() .. "/missal" end

local function read(path)
    local f = io.open(path, "rb")
    if not f then return end
    local s = f:read("*a")
    f:close()
    return s
end

local function write(path, text)
    local f = io.open(path .. ".tmp", "wb")
    if not f then return false end
    local ok = f:write(text)
    ok = f:close() and ok
    return ok and os.rename(path .. ".tmp", path) and true or false
end

function Get.installed(dir)
    local text = read((dir or Get.dir()) .. "/packs.json")
    local ok, t = pcall(function() return text and require("rapidjson").decode(text) end)
    return ok and type(t) == "table" and t or {}
end

function Get.missing(manifest, dir)
    local have, out = Get.installed(dir), {}
    for __, p in ipairs(manifest.packs) do
        if have[p.id] ~= p.sha256 then table.insert(out, p) end
    end
    return out
end

--- Days until the calendar ends (negative: it has ended), or nil without a calendar.
function Get.daysLeft(today)
    local Logic = require("missallogic")
    local index = Data:index("mass")
    local last = index and Logic.parse(index.to) and Logic.dayNumber(index.to)
    return last and last - Logic.dayNumber(today) or nil
end

-- The network and the unpacking; these run in the child ------------------------------------

--- GET url into `sink`. Returns the HTTP code, or nil and an error.
local function request(url, sink, headers)
    local http, socketutil = require("socket.http"), require("socketutil")
    socketutil:set_timeout(20, -1)
    local ok, code, __, status = pcall(function()
        local socket = require("socket")
        return socket.skip(1, http.request{ url = url, method = "GET", sink = sink, headers = headers })
    end)
    socketutil:reset_timeout()
    if not ok then return nil, tostring(code) end
    if type(code) ~= "number" then return nil, tostring(code or status) end
    return code
end

local function sizeOf(path) return lfs.attributes(path, "size") or 0 end

--- Fetch a pack into `part`, going on from what is there. Returns true, or nil and an error kind.
local function download(url, part, size)
    local tries = 0
    while sizeOf(part) ~= size do
        local have = sizeOf(part)
        if have > size then os.remove(part) have = 0 end
        local f = io.open(part, "ab")
        if not f then return nil, "disk" end
        local full = false
        local code, err = request(url, function(chunk)
            if chunk and not f:write(chunk) then full = true return nil, "disk" end
            return 1
        end, have > 0 and { ["Range"] = "bytes=" .. have .. "-" } or nil)
        if not f:close() or full then return nil, "disk" end
        local good = code == 206 or code == 200 and have == 0
        if code and not good then
            os.remove(part) -- an error page, or a server that starts again from the beginning
            if code == 404 then return nil, "notfound" end
        end
        if sizeOf(part) ~= size then
            if err then print("Missal: download:", err) end
            tries = sizeOf(part) > have and 0 or tries + 1
            if tries >= 3 then return nil, "network" end
            ffiUtil.sleep(3)
        end
    end
    return true
end

local function checksum(path)
    local sha = require("ffi/sha2").sha256()
    local f = io.open(path, "rb")
    if not f then return end
    while true do
        local chunk = f:read(256 * 1024)
        if not chunk then break end
        sha(chunk)
    end
    f:close()
    return sha()
end

local function unpackInto(dir, zip, count, progress)
    local reader = require("ffi/archiver").Reader:new()
    if not reader:open(zip) then return nil, "damaged" end
    local indexes, n = {}, 0
    for entry in reader:iterate() do
        if entry.mode == "file" then
            if not Get.safeName(entry.path) then reader:close() return nil, "damaged" end
            local dest = dir .. "/" .. entry.path
            if entry.path:sub(1, 6) == "index/" then
                table.insert(indexes, dest)
                dest = dest .. ".new"
            end
            os.remove(dest)
            if not reader:extractToPath(entry.index, dest) or sizeOf(dest) ~= tonumber(entry.size) then
                reader:close()
                return nil, "disk"
            end
            n = n + 1
            if n % 100 == 0 then progress(n) end
        end
    end
    local err = reader.err
    reader:close()
    if err or n ~= count then return nil, "damaged" end
    for __, dest in ipairs(indexes) do
        if not os.rename(dest .. ".new", dest) then return nil, "disk" end
    end
    return true
end

--- Months that a new calendar no longer has, long past, are dropped.
function Get.dropOldMonths(dir, from)
    if type(from) ~= "string" or not from:find("^%d%d%d%d%-%d%d%-%d%d$") then return end
    for __, kind in ipairs{ "mass", "hours" } do
        local base = dir .. "/" .. kind
        if lfs.attributes(base, "mode") == "directory" then
            local old = {}
            for name in lfs.dir(base) do
                if name:find("^%d%d%d%d%-%d%d$") and name < from:sub(1, 7) then table.insert(old, base .. "/" .. name) end
            end
            for __, path in ipairs(old) do
                for name in lfs.dir(path) do
                    if name:find("^%d%d%d%d%-%d%d%-%d%d%-[%w%-]+%.epub$") then os.remove(path .. "/" .. name) end
                end
                lfs.rmdir(path) -- fails if anything else is in it, which is right
            end
        end
    end
end

--- Everything for the packs. `say(text)` reports: "get I BYTES", "check I", "unpack I N".
function Get.work(base, packs, dir, from, say)
    local tmp = dir .. "/download"
    if not util.makePath(tmp) then return "disk" end
    util.makePath(dir .. "/index")
    local wanted = {}
    for __, p in ipairs(packs) do wanted[p.sha256:sub(1, 16) .. ".zip"] = true end
    for name in lfs.dir(tmp) do
        if name:find("^%x+%.zip$") and not wanted[name] then os.remove(tmp .. "/" .. name) end
    end
    for i, p in ipairs(packs) do
        local part = tmp .. "/" .. p.sha256:sub(1, 16) .. ".zip"
        say("get " .. i)
        local ok, err = download(base .. p.file, part, p.size)
        if not ok then return err end
        say("check " .. i)
        if checksum(part) ~= p.sha256 then os.remove(part) return "damaged" end
        say("unpack " .. i .. " 0")
        ok, err = unpackInto(dir, part, p.files, function(n) say("unpack " .. i .. " " .. n) end)
        if not ok then
            if err == "damaged" then os.remove(part) end
            return err
        end
        if p.id == "calendar" then Get.dropOldMonths(dir, from) end
        local have = Get.installed(dir)
        have[p.id] = p.sha256
        if not write(dir .. "/packs.json", require("rapidjson").encode(have)) then return "disk" end
        os.remove(part)
    end
    lfs.rmdir(tmp)
    return "ok"
end

-- The screen ------------------------------------------------------------------------------

local function mb(bytes) return math.max(1, math.floor(bytes / 1e6 + 0.5)) end

local PROBLEMS = {
    network = _("The connection was lost. What has arrived is kept: try again and it goes on from there."),
    notfound = _("The files are not on the download page just now. Try again later."),
    damaged = _("The files did not arrive whole. Try again."),
    disk = _("The files could not be saved. Is the storage full?"),
}

function Get.baseUrl()
    local url = Data.settings and Data.settings:readSetting("download_url")
    return type(url) == "string" and url:find("^https?://") and url:gsub("/+$", "") .. "/" or Get.URL
end

--- Returns the manifest, or nil and a text for the user.
function Get.fetchManifest()
    local parts, total = {}, 0
    local code, err = request(Get.baseUrl() .. "manifest.json", function(chunk)
        if chunk then
            total = total + #chunk
            if total > 100000 then return nil, "too large" end
            table.insert(parts, chunk)
        end
        return 1
    end)
    if code ~= 200 then
        logger.warn("Missal: manifest:", code or err)
        return nil, code == 404 and PROBLEMS.notfound or _("The download page could not be reached.")
    end
    local ok, m = pcall(function() return require("rapidjson").decode(table.concat(parts)) end)
    m = ok and Get.checkManifest(m)
    if not m then return nil, _("The download page gave an answer this version of the app does not understand. There may be a newer app.") end
    return m
end

function Get.run(manifest, packs, done)
    local dir = Get.dir()
    if not util.makePath(dir) then return UI.message(PROBLEMS.disk) end
    local need = 0
    for __, p in ipairs(packs) do need = need + 2 * p.size + p.files * Get.CLUSTER / 2 end
    local ok, usage = pcall(util.diskUsage, dir)
    local free = ok and type(usage) == "table" and usage.available
    if free and free < need then
        return UI.message(T(_("There is too little room: about %1 MB is needed and %2 MB is free."), mb(need), mb(free)))
    end
    local base, status = Get.baseUrl(), dir .. "/download.status"
    os.remove(status)
    local pid = ffiUtil.runInSubProcess(function()
        local called, result = xpcall(function()
            return Get.work(base, packs, dir, manifest.from, function(text) write(status, text) end)
        end, debug.traceback)
        if not called then print("Missal: download failed:", result) end
        write(status, "end " .. (called and result or "damaged"))
    end)
    if not pid then return UI.message(_("The download could not be started.")) end
    Get.pid = pid
    UIManager:preventStandby()

    local ButtonDialog = require("ui/widget/buttondialog")
    local dialog, shown, cancelled
    local function describe(state)
        local what, i, n = (state or "get 1"):match("^(%l+) (%d+) ?(%d*)$")
        local p = packs[tonumber(i) or 1]
        if not p then return end
        local head = #packs > 1 and T(_("Part %1 of %2: %3"), i or 1, #packs, tostring(p.label or p.id)) or tostring(p.label or p.id)
        if what == "check" then return head .. "\n\n" .. _("Checking…") end
        if what == "unpack" then
            return head .. "\n\n" .. T(_("Unpacking: %1%"), math.floor((tonumber(n) or 0) / p.files * 100))
        end
        local have = sizeOf(dir .. "/download/" .. p.sha256:sub(1, 16) .. ".zip")
        return head .. "\n\n" .. T(_("%1 of %2 MB"), math.floor(have / 1e6), mb(p.size))
    end
    dialog = ButtonDialog:new{
        title = describe(), title_align = "center", dismissable = false,
        buttons = { { { text = _("Stop"), callback = function()
            cancelled = true
            ffiUtil.terminateSubProcess(pid)
        end } } },
    }
    shown = dialog.title
    UIManager:show(dialog)

    local function poll()
        if not ffiUtil.isSubProcessDone(pid) then
            local text = not cancelled and describe(read(status))
            if text and text ~= shown then
                shown = text
                dialog:setTitle(text)
            end
            -- also counts as use, so that the device does not go to sleep half-way
            UIManager.event_hook:execute("InputEvent")
            return UIManager:scheduleIn(2, poll)
        end
        Get.pid = nil
        UIManager:allowStandby()
        UIManager:close(dialog)
        local result = (read(status) or ""):match("^end (%l+)$")
        os.remove(status)
        Data:reset()
        if result == "ok" then
            UI.message(_("The missal is ready. It works without Wi-Fi from now on."))
        elseif cancelled then
            UI.message(_("Stopped. What has arrived is kept, and the next download goes on from there."))
        else
            UI.message(PROBLEMS[result] or _("The download stopped before the end. Try again and it goes on from there."))
        end
        if done then done() end
    end
    UIManager:scheduleIn(1, poll)
end

local function newer(a, b)
    local function key(v)
        local x, y, z = tostring(v):match("^(%d+)%.(%d+)%.?(%d*)")
        return x and x * 1e6 + y * 1e3 + (tonumber(z) or 0) or 0
    end
    return key(a) > key(b)
end
Get.newer = newer

--- Ask the page what there is, then the user what to get. `done` runs after a download.
function Get.open(done)
    if Get.pid then return UI.message(_("A download is already running.")) end
    NetworkMgr:runWhenConnected(function()
        local wait = UI.message(_("Looking at the download page…"))
        UIManager:forceRePaint()
        UIManager:tickAfterNext(function()
            local called, manifest, err = pcall(Get.fetchManifest)
            UIManager:close(wait)
            if not called then logger.warn("Missal: manifest:", manifest) manifest = nil end
            if not manifest then return UI.message(err or _("The download page could not be reached.")) end
            local note = newer(manifest.app, Get.VERSION)
                and "\n\n" .. T(_("There is a newer version of the app itself (%1). Get it at %2"), tostring(manifest.app), tostring(manifest.page)) or ""
            local packs = Get.missing(manifest)
            if #packs == 0 then return UI.message(T(_("Everything is up to date. The calendar runs to %1."), tostring(manifest.to)) .. note) end

            local ButtonDialog = require("ui/widget/buttondialog")
            local dialog
            local function choice(text, list)
                local size = 0
                for __, p in ipairs(list) do size = size + p.size end
                return { { text = T(text, mb(size)), callback = function()
                    UIManager:close(dialog)
                    UI.safely(Get.run, manifest, list, done)
                end } }
            end
            local plain, rows = {}, {}
            for __, p in ipairs(packs) do if p.id ~= "chant" then table.insert(plain, p) end end
            table.insert(rows, choice(#plain == 0 and _("Get the chant (%1 MB)") or _("Get everything (%1 MB)"), packs))
            if #plain > 0 and #plain < #packs then table.insert(rows, choice(_("Without the chant (%1 MB)"), plain)) end
            table.insert(rows, { { text = _("Not now"), callback = function() UIManager:close(dialog) end } })
            dialog = ButtonDialog:new{
                title = T(_("Calendar from %1 to %2.\n\nThis takes some minutes. Keep the device charged and near your Wi-Fi."),
                    tostring(manifest.from), tostring(manifest.to)) .. note,
                title_align = "center", buttons = rows,
            }
            UIManager:show(dialog)
        end)
    end)
end

return Get
