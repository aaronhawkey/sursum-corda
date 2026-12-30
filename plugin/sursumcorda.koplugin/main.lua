--[[ Missal & prayers: today's Mass, readings, hours and prayers in one or two taps. ]]
local DataStorage = require("datastorage")
local Dispatcher = require("dispatcher")
local LuaSettings = require("luasettings")
local UIManager = require("ui/uimanager")
local WidgetContainer = require("ui/widget/container/widgetcontainer")
local Chant = require("missalchant")
local Data = require("missaldata")
local Get = require("missalget")
local Logic = require("missallogic")
local Net = require("missalnet")
local Reader = require("missalreader")
local UI = require("missalui")
local logger = require("logger")
local _ = require("gettext")
local T = require("ffi/util").template
local str, tbl = Data.str, Data.tbl

local LAYOUT_NAMES = {
    stacked = _("Latin over English"), side = _("Side by side"), la = _("Latin only"), en = _("English only"),
}

local Missal = WidgetContainer:extend{
    name = "missal",
    is_doc_only = false,
}

local started = false -- first instance since KOReader started?

-- The Missal entry comes first in the main tab, in both the file browser and the reader.
for __, name in ipairs{ "ui/elements/filemanager_menu_order", "ui/elements/reader_menu_order" } do
    local ok, order = pcall(require, name)
    if ok and type(order) == "table" and type(order.main) == "table" and order.main[1] ~= "missal" then
        table.insert(order.main, 1, "missal")
    end
end

function Missal:init()
    -- one settings object for all instances, so none overwrites another
    if not Data.settings then
        Data.settings = LuaSettings:open(DataStorage:getSettingsDir() .. "/missal.lua")
    end
    self.settings = Data.settings
    local ok, err = pcall(Reader.patchHistory)
    if not ok then logger.warn("Missal: history not patched:", err) end
    self:onDispatcherRegisterActions()
    self.ui.menu:registerToMainMenu(self)
    if self.document then self:listenFirst() end
    if not started then
        started = true
        if self.settings:isTrue("show_at_start") then
            UIManager:nextTick(function()
                if not (self.is_missal_doc) then self:onMissalToday() end
            end)
        end
    end
end

function Missal:onDispatcherRegisterActions()
    Dispatcher:registerAction("missal_today", { category = "none", event = "MissalToday", title = _("Sursum Corda: Today page"), general = true })
    Dispatcher:registerAction("missal_mass", { category = "none", event = "MissalMass", title = _("Sursum Corda: today's Latin Mass"), general = true })
    Dispatcher:registerAction("missal_hour", { category = "none", event = "MissalHour", title = _("Sursum Corda: the hour for now"), general = true })
    Dispatcher:registerAction("missal_search", { category = "none", event = "MissalSearch", title = _("Sursum Corda: search prayers"), general = true, separator = true })
end

function Missal:addToMainMenu(menu_items)
    menu_items.missal = {
        text_func = function() return self.is_missal_doc and _("Back to Today (Sursum Corda)") or _("Sursum Corda: today") end,
        callback = function() UI.safely(self.onMissalToday, self, self.is_missal_doc) end,
    }
end

-- Settings are written when KOReader saves its own, and right away for choices the user makes.
function Missal:onFlushSettings()
    self.settings:flush()
end

-- Reader hooks -----------------------------------------------------------------

-- KOReader's own docsettingtweak plugin ends this event, and it is loaded before us. So listen from
-- the front of the line (after the view, which must stay first), and keep our texts to ourselves.
function Missal:listenFirst()
    local first = WidgetContainer:new{}
    first.handleEvent = function(__, event)
        if event.handler ~= "onDocSettingsLoad" or self.is_missal_doc then return false end
        local doc_settings, document = unpack(event.args, 1, event.args.n)
        if not (document and Data:owns(document.file)) then return false end
        Reader.attach(self, doc_settings)
        return true
    end
    table.insert(self.ui, 2, first)
end

function Missal:onReaderReady()
    if self.is_missal_doc then Reader.ready(self) end
end

function Missal:onSaveSettings()
    -- without the checksum KOReader cannot file an archive copy of the settings either
    if self.is_missal_doc then self.ui.doc_settings:delSetting("partial_md5_checksum") end
end

function Missal:onCloseDocument()
    if not self.is_missal_doc then return end
    local ok, err = pcall(Reader.savePosition, self)
    if not ok then logger.warn("Missal: position not saved:", err) end
end

function Missal:onSuspend()
    if self.is_missal_doc and self.ui.document then
        pcall(Reader.savePosition, self)
        self.settings:flush()
    end
end

-- Today page ---------------------------------------------------------------------

--- keep_date: show the day of the text now open (coming back from Sunday's Mass on a Friday).
function Missal:onMissalToday(keep_date)
    UI.closeAll(true)
    local date
    if keep_date == true and Reader.ctx then date = Reader.ctx.date end
    local ok, page = pcall(function() return require("missaltoday"):new{ plugin = self, date = date } end)
    if not ok then
        logger.err("Missal: Today page failed:", page)
        UI.message(_("The Today page could not be shown. The details are in KOReader's log."))
        return true
    end
    self.today = page
    UI.show(page)
    return true
end

function Missal:download(done)
    Get.open(function()
        if done and self.today and not self.today.closed then done() end
        self:refreshToday()
    end)
end

function Missal:refreshToday()
    if self.today and not self.today.closed then self.today:refresh() end
end

function Missal:leave()
    UI.closeAll()
    Data:release()
    if self.is_missal_doc and self.ui.document then
        Reader.ctx = nil
        self.ui:onClose()
        self.ui:showFileManager()
    end
end

function Missal:onMissalMass()
    self:openMass(Logic.today())
    return true
end

function Missal:onMissalHour()
    local hours = Data:hourList()
    local i, offset = Logic.suggestHour(hours, os.date("%H:%M"))
    if not i then
        self:complain("hours")
    else
        self:openHour(Logic.addDays(Logic.today(), offset), hours[i].id)
    end
    return true
end

function Missal:onMissalSearch()
    self:searchDialog()
    return true
end

--- Explain why something of an index is not there.
function Missal:complain(name)
    if not Data:dir() then
        return self:download()
    end
    local index, err = Data:index(name)
    if not index then
        return UI.message(T(err == "damaged" and _("The file index/%1.json is damaged. Get it again from the missal menu: “Download and update”.")
            or _("The file index/%1.json is missing. Get it from the missal menu: “Download and update”."), name))
    end
    UI.message(T(_("There is nothing for this day.\n\nThe data runs from %1 to %2."), tostring(index.from), tostring(index.to)))
end

-- Opening texts ------------------------------------------------------------------

--- ctx: kind, date, chant_date, id, title, base (path relative to the data folder)
function Missal:openText(ctx)
    local path, problem = Data:usable(ctx.base)
    if not path then
        return UI.message(T(problem == "damaged" and _("This file is damaged:\n\n%1\n\nCopy the missal folder to the device again.")
            or _("This file is not on the device:\n\n%1"), tostring(ctx.base)))
    end
    ctx.key = ctx.key or table.concat({ ctx.kind, ctx.chant_date or ctx.date or "", ctx.id or "" }, "/")
    if ctx.kind == "mass" and self.settings:nilOrTrue("chant") and Chant.available() then
        local wait = UI.message(_("Setting the chant…"))
        UIManager:forceRePaint()
        local mixed = Chant.prepare(self.settings, ctx.chant_date, ctx.id, ctx.base)
        UIManager:close(wait)
        if mixed then path = Data:path(mixed) end
    end
    ctx.file = path
    if self.ui.document and self.ui.document.file == path and not ctx.force then
        Reader.ctx = ctx
        UI.closeAll()
        return
    end
    self:switchTo(path, ctx)
end

function Missal:switchTo(path, ctx)
    UI.closeAll(true)
    if self.ui.document then
        self.ui:handleEvent(require("ui/event"):new("CloseReaderMenu"))
        self.ui:handleEvent(require("ui/event"):new("CloseConfigMenu"))
        -- closing first lets the old text save its place under its own name
        self.ui.tearing_down = true
        self.ui.dithered = nil
        self.ui.highlight:onClose()
        self.ui:onClose(false)
    end
    Reader.ctx = ctx
    local ReaderUI = require("apps/reader/readerui")
    if ctx then
        local wait = UI.message(T(_("Opening %1…"), ctx.title or _("text")))
        UIManager:forceRePaint()
        ReaderUI:showReader(path, nil, true, nil, function()
            UIManager:close(wait)
            -- "seamless" opening does not clear the screen; do it once, for a clean page
            UIManager:nextTick(function() UIManager:setDirty("all", "full") end)
        end)
    else
        ReaderUI:showReader(path)
    end
end

function Missal:openMass(date, mass)
    local day = Data:massDay(date)
    local masses = day and tbl(day.masses) or {}
    if not mass then
        if #masses == 0 then
            if #Data:extras() > 0 then return self:showMasses(date) end
            return self:complain("mass")
        end
        if #masses > 1 then return self:showMasses(date) end
        mass = masses[1]
    end
    -- chant_date: the key of chant.json "days"; `date` is the day to go back to
    self:openText{ kind = "mass", date = date, chant_date = mass.extra and "extra" or date, id = tostring(mass.id),
        title = #masses == 1 and not mass.extra and str(day.title_en) or str(mass.label) or _("Mass"), base = mass.file }
end

function Missal:showMasses(date)
    UI.list{
        title = _("Latin Mass"),
        items_func = function()
            local items = {}
            local day = Data:massDay(date)
            if day then
                table.insert(items, { heading = str(day.title_en) or str(day.title) or date })
                for __, m in ipairs(tbl(day.masses)) do
                    table.insert(items, { text = str(m.label) or tostring(m.id), bold = true, callback = function() self:openMass(date, m) end })
                end
            end
            local extras = Data:extras()
            if #extras > 0 then
                table.insert(items, { heading = _("Other Masses") })
                for __, m in ipairs(extras) do
                    table.insert(items, { text = str(m.label) or tostring(m.id), callback = function()
                        self:openMass(date, { id = m.id, label = m.label, file = m.file, extra = true })
                    end })
                end
            end
            if #items == 0 then table.insert(items, { note = _("No Masses found.") }) end
            return items
        end,
    }
end

function Missal:openHour(date, id)
    local file = Data:hourFile(date, id)
    if not file then return self:complain("hours") end
    local label = id
    for __, h in ipairs(Data:hourList()) do
        if h.id == id then label = str(h.label) or id end
    end
    self:openText{ kind = "hour", date = date, id = id, title = label, base = file }
end

--- The hour before or after, across midnight.
function Missal:neighbourHour(ctx, step)
    local hours = Data:hourList()
    for i, h in ipairs(hours) do
        if h.id == ctx.id then
            local j, date = i + step, ctx.date
            if j < 1 then j, date = #hours, Logic.addDays(date, -1) end
            if j > #hours then j, date = 1, Logic.addDays(date, 1) end
            if Data:hourFile(date, hours[j].id) then return date, hours[j] end
            return
        end
    end
end

function Missal:showHours(date)
    local now = Logic.suggestHour(Data:hourList(), os.date("%H:%M"))
    local day = Data:hourDay(date)
    UI.list{
        title = _("Hours"),
        items_func = function()
            local items = { { heading = require("missaltoday").longDate(date) .. (day and str(day.title_en) and "  ·  " .. day.title_en or "") } }
            for i, h in ipairs(Data:hourList()) do
                local there = Data:hourFile(date, h.id)
                local sub = str(h.label_la)
                if i == now and date == Logic.today() then sub = (sub and sub .. "  ·  " or "") .. _("now") end
                table.insert(items, { text = str(h.label) or h.id, sub = sub, bold = i == now and date == Logic.today(), dim = not there,
                    callback = function() self:openHour(date, h.id) end })
            end
            return items
        end,
    }
end

-- New Mass -------------------------------------------------------------------------

function Missal:openNewMass(date)
    local function open(list)
        if #list == 1 then
            return self:openText{ kind = "newmass", date = date, id = "1", title = list[1].label, base = list[1].file }
        end
        UI.list{
            title = _("New Mass readings"),
            items_func = function()
                local items = { { heading = require("missaltoday").longDate(date) } }
                for i, m in ipairs(list) do
                    table.insert(items, { text = m.label, bold = true, callback = function()
                        self:openText{ kind = "newmass", date = date, id = tostring(i), title = m.label, base = m.file }
                    end })
                end
                return items
            end,
        }
    end
    local list = Net.list(date)
    if #list > 0 then return open(list) end
    if not Data:dir() then return self:complain("mass") end
    Net.fetch(date, open)
end

-- Prayers ---------------------------------------------------------------------------

function Missal:pinnedPrayers()
    local out = {}
    for __, id in ipairs(self.settings:readSetting("pinned") or {}) do
        local p = Data:prayer(id)
        if p then table.insert(out, p) end
    end
    return out
end

function Missal:isPinned(id)
    for i, pinned in ipairs(self.settings:readSetting("pinned") or {}) do
        if pinned == id then return i end
    end
end

function Missal:togglePin(id)
    local pins = self.settings:readSetting("pinned") or {}
    local i = self:isPinned(id)
    if i then table.remove(pins, i) else table.insert(pins, id) end
    self.settings:saveSetting("pinned", pins)
    self.settings:flush()
end

function Missal:openPrayer(p)
    self:openText{ kind = "prayer", id = p.id, title = p.title, base = p.file,
        date = self.today and not self.today.closed and self.today.date or nil, key = "prayer/" .. tostring(p.id) }
end

--- Long press on a pinned prayer: unpin or move it to the front.
function Missal:prayerDialog(p, after)
    local ButtonDialog = require("ui/widget/buttondialog")
    local dialog
    local pinned = self:isPinned(p.id)
    local rows = { { { text = pinned and _("Unpin") or _("Pin to the Today page"), callback = function()
        UIManager:close(dialog)
        self:togglePin(p.id)
        after()
    end } } }
    if pinned and pinned > 1 then
        table.insert(rows, { { text = _("Move to the front"), callback = function()
            UIManager:close(dialog)
            local pins = self.settings:readSetting("pinned")
            table.insert(pins, 1, table.remove(pins, pinned))
            self.settings:flush()
            after()
        end } })
    end
    dialog = ButtonDialog:new{ title = p.title, title_align = "center", buttons = rows }
    UIManager:show(dialog)
end

function Missal:prayerItem(p, page)
    local pinned = self:isPinned(p.id)
    local la = str(p.title_la)
    return {
        text = str(p.title) or p.id, sub = la ~= p.title and la or nil,
        mark = pinned and "★" or "☆",
        mark_callback = function() self:togglePin(p.id) page():refresh() end,
        callback = function() self:openPrayer(p) end,
        hold_callback = function() self:prayerDialog(p, function() page():refresh() end) end,
    }
end

--- A list of prayers; list_func is asked again after every change.
function Missal:prayerList(title, list_func, empty)
    local page
    page = UI.list{
        title = title,
        search_callback = function() self:searchDialog() end,
        on_close = function() self:refreshBelow() end,
        items_func = function()
            local items = {}
            for __, p in ipairs(list_func()) do table.insert(items, self:prayerItem(p, function() return page end)) end
            if #items == 0 then table.insert(items, { note = empty or _("Nothing here.") }) end
            return items
        end,
    }
end

-- After pins changed in a list on top: redraw what lies under it.
function Missal:refreshBelow()
    local top = UI.open[#UI.open]
    if top and top.refresh then top:refresh() end
end

--- Prayers that prayers.json suggests for this day and time.
function Missal:dailyPrayers()
    local daily = tbl(tbl(Data:index("prayers")).daily)
    local seen, out = {}, {}
    local day = Data:massDay(Logic.today())
    local MYSTERIES = { joyful = true, sorrowful = true, glorious = true, luminous = true }
    local mystery = Logic.mysteries(Logic.today(), self.settings:nilOrTrue("luminous"), day and str(day.season))
    local function add(ids)
        for __, id in ipairs(tbl(ids)) do
            local p = Data:prayer(id)
            -- the file's weekly order of the rosary may differ from the one chosen in the settings
            local other = p and mystery and MYSTERIES[id:match("^rosary%-(%a+)$") or ""] and id ~= "rosary-" .. mystery
            if other then p = Data:prayer("rosary-" .. mystery) id = "rosary-" .. mystery end
            if p and not seen[id] then
                seen[id] = true
                table.insert(out, p)
            end
        end
    end
    local WD = { "sunday", "monday", "tuesday", "wednesday", "thursday", "friday", "saturday" }
    add(daily[Logic.dayPart(tonumber(os.date("%H")))])
    add(tbl(daily.weekday)[WD[Logic.weekday(Logic.today())]])
    if day and str(day.season) then add(tbl(daily.season)[day.season]) end
    add(daily.always)
    return out
end

function Missal:showPrayers()
    if #Data:prayers() == 0 then return self:complain("prayers") end
    local page
    page = UI.list{
        title = _("Prayers"),
        search_callback = function() self:searchDialog() end,
        on_close = function() self:refreshBelow() end,
        items_func = function()
            local items = { { field = _("Search all prayers…"), callback = function() self:searchDialog() end } }
            local pins = self:pinnedPrayers()
            if #pins > 0 then
                table.insert(items, { heading = _("Pinned") })
                for __, p in ipairs(pins) do table.insert(items, self:prayerItem(p, function() return page end)) end
            end
            table.insert(items, { heading = _("Browse") })
            local daily = self:dailyPrayers()
            if #daily > 0 then
                table.insert(items, { text = _("For now"), sub = _("Suited to this day and time"),
                    callback = function() self:prayerList(_("For now"), function() return self:dailyPrayers() end) end })
            end
            local count = {}
            for __, p in ipairs(Data:prayers()) do count[p.category or ""] = (count[p.category or ""] or 0) + 1 end
            for __, c in ipairs(tbl(tbl(Data:index("prayers")).categories)) do
                if count[c.id] then
                    table.insert(items, { text = str(c.label) or c.id,
                        sub = count[c.id] == 1 and _("1 prayer") or T(_("%1 prayers"), count[c.id]),
                        callback = function()
                            self:prayerList(str(c.label) or c.id, function()
                                local list = {}
                                for __, p in ipairs(Data:prayers()) do if p.category == c.id then table.insert(list, p) end end
                                return list
                            end)
                        end })
                end
            end
            return items
        end,
    }
end

function Missal:searchDialog(text)
    if #Data:prayers() == 0 then return self:complain("prayers") end
    local InputDialog = require("ui/widget/inputdialog")
    local dialog
    local function run()
        local query = dialog:getInputText()
        if Logic.fold(query) == "" then return end
        UIManager:close(dialog)
        local list = Logic.search(Data:prayers(), query)
        self:prayerList(T(_("%1 found: %2"), #list, query), function() return list end,
            _("No prayer has all these words.\n\nAccents and capitals do not matter; try fewer or shorter words."))
    end
    dialog = InputDialog:new{
        title = _("Search prayers"),
        input = text or "",
        input_hint = _("Words from title or text"),
        buttons = { {
            { text = _("Cancel"), id = "close", callback = function() UIManager:close(dialog) end },
            { text = _("Search"), is_enter_default = true, callback = run },
        } },
    }
    UIManager:show(dialog)
    dialog:onShowKeyboard()
end

function Missal:openRosary(date, show_all)
    local day = Data:massDay(date)
    local mystery = Logic.mysteries(date, self.settings:nilOrTrue("luminous"), day and str(day.season))
    local today, list = Data:rosary(mystery)
    if #list == 0 then return self:complain("prayers") end
    -- today's guide opens at once; the others are in the prayer categories, or by a long press
    if today and not show_all then return self:openPrayer(today) end
    self:prayerList(_("Rosary"), function() return list end)
end

-- Devotionals ------------------------------------------------------------------------

function Missal:openDevotional(item, date)
    if self.settings:readSetting("devotional") ~= item.dev.id then
        self.settings:saveSetting("devotional", item.dev.id)
        self.settings:flush()
    end
    self:openText{ kind = "devotional", date = date, id = tostring(item.dev.id), title = str(item.entry.title) or item.dev.title,
        base = item.entry.file }
end

function Missal:showDevotionals(date)
    UI.list{
        title = _("Devotionals"),
        items_func = function()
            local items = {}
            local devs = Data:devotionals(date)
            if #devs > 0 then
                table.insert(items, { heading = require("missaltoday").longDate(date) })
                for __, d in ipairs(devs) do
                    table.insert(items, { text = str(d.dev.title) or d.dev.id, sub = str(d.entry.title), bold = true,
                        callback = function() self:openDevotional(d, date) end })
                end
            end
            table.insert(items, { heading = _("My own") })
            local mine = Data:myDevotionals()
            for __, m in ipairs(mine) do
                table.insert(items, { text = m.label, callback = function() self:switchTo(m.path) end })
            end
            if #mine == 0 then
                table.insert(items, { note = _("Put any EPUB or PDF into the folder my-devotionals inside the missal folder, and it is listed here.\n\nThese open as ordinary books: KOReader remembers your place in them.") })
            end
            return items
        end,
    }
end

-- Options while reading ----------------------------------------------------------------

function Missal:setLayout(layout)
    self.settings:saveSetting("layout", layout)
    self.settings:flush()
    self:reopen()
end

--- Open the current text again after a change, near the same place.
function Missal:reopen()
    if not (self.is_missal_doc and self.ui.document) then return end
    local ctx = Reader.ctx
    if not (ctx and ctx.base) then
        return self.ui:reloadDocument(nil, true)
    end
    -- a copy: the old one is still needed to save the place while closing
    self:openText{ kind = ctx.kind, date = ctx.date, chant_date = ctx.chant_date, id = ctx.id, title = ctx.title,
        base = ctx.base, key = ctx.key, force = true }
end

function Missal:showOptions()
    local ButtonDialog = require("ui/widget/buttondialog")
    local ctx = Reader.ctx or {}
    local dialog
    local rows = {}
    local function button(text, cb)
        return { text = text, font_bold = false, callback = function() UIManager:close(dialog) UI.safely(cb) end }
    end
    if ctx.kind ~= "newmass" and ctx.kind ~= "devotional" then
        local current = Reader.currentLayout(self.settings)
        local function layout(id)
            return button((id == current and "✓ " or "") .. LAYOUT_NAMES[id], function()
                if id ~= current then self:setLayout(id) end
            end)
        end
        table.insert(rows, { layout("stacked"), layout("side") })
        table.insert(rows, { layout("la"), layout("en") })
    end
    if ctx.kind == "mass" and Chant.available() then
        local on = self.settings:nilOrTrue("chant")
        table.insert(rows, { button(on and _("✓ Chant") or _("Show chant"), function()
            self.settings:saveSetting("chant", not on)
            self.settings:flush()
            self:reopen()
        end) })
        if on then
            local c = Chant.current(self.settings, ctx.chant_date, ctx.id)
            table.insert(rows, { button(T(_("Chant setting: %1"), Chant.label(c.setting_entry, c.setting, c.setting_suggested, _("choose…"))),
                function() self:pickChant("setting") end) })
            table.insert(rows, { button(T(_("Creed: %1"), Chant.label(c.credo_entry, c.credo, c.credo_suggested, _("choose…"))),
                function() self:pickChant("credo") end) })
        end
    end
    if ctx.kind == "hour" then
        local row = {}
        for __, step in ipairs{ -1, 1 } do
            local date, hour = self:neighbourHour(ctx, step)
            if date then
                local label = str(hour.label) or hour.id
                table.insert(row, button(step < 0 and "‹ " .. label or label .. " ›", function() self:openHour(date, hour.id) end))
            end
        end
        if #row > 0 then table.insert(rows, row) end
    end
    if ctx.kind == "prayer" and ctx.id then
        table.insert(rows, { button(self:isPinned(ctx.id) and _("★ Unpin this prayer") or _("☆ Pin this prayer"), function()
            self:togglePin(ctx.id)
            UI.message(self:isPinned(ctx.id) and _("Pinned to the Today page.") or _("No longer pinned."), 2)
        end) })
    end
    table.insert(rows, {
        button(_("Contents"), function() self.ui:handleEvent(require("ui/event"):new("ShowToc")) end),
        button(_("KOReader menu"), function() self.ui.menu:onShowMenu() end),
    })
    dialog = ButtonDialog:new{ title = ctx.title or _("Options"), title_align = "center", width_factor = 0.94, buttons = rows }
    UIManager:show(dialog)
end

function Missal:pickChant(what)
    local ctx = Reader.ctx
    local index = Chant.index()
    if not (ctx and index) then return end
    local c = Chant.current(self.settings, ctx.chant_date, ctx.id)
    local sug = str(Chant.suggested(ctx.chant_date, ctx.id)[what])
    local function choose(value)
        return function()
            Chant.choose(self.settings, ctx.chant_date, ctx.id, what, value)
            self:reopen()
        end
    end
    UI.list{
        title = what == "setting" and _("Chant setting") or _("Creed"),
        items_func = function()
            local items = {}
            local list = tbl(what == "setting" and index.settings or index.credos)
            local function add(e, is_sug)
                local id, sub = e.id, str(e["for"])
                if is_sug then sub = (sub and sub .. "  ·  " or "") .. _("suggested for this Mass") end
                table.insert(items, { text = str(e.label) or id, sub = sub, bold = id == c[what], mark = id == c[what] and "✓" or nil,
                    callback = choose(id) })
            end
            for __, e in ipairs(list) do if e.id == sug then add(e, true) end end
            for __, e in ipairs(list) do if e.id ~= sug then add(e) end end
            table.insert(items, { text = _("Text only"), mark = c[what] == "none" and "✓" or nil, callback = choose("none") })
            return items
        end,
    }
end

--- Turning past the last page.
function Missal:showEndDialog()
    if self.end_dialog and UIManager:isWidgetShown(self.end_dialog) then return end
    local ButtonDialog = require("ui/widget/buttondialog")
    local ctx = Reader.ctx or {}
    local rows = {}
    local function button(text, cb)
        return { text = text, callback = function() UIManager:close(self.end_dialog) UI.safely(cb) end }
    end
    if ctx.kind == "hour" then
        local date, hour = self:neighbourHour(ctx, 1)
        if date then
            table.insert(rows, { button(T(_("Next: %1"), str(hour.label) or hour.id), function() self:openHour(date, hour.id) end) })
        end
    end
    table.insert(rows, { button(_("Back to Today"), function() self:onMissalToday(true) end) })
    table.insert(rows, { button(_("To the beginning"), function() self.ui.gotopage:onGoToBeginning() end) })
    self.end_dialog = ButtonDialog:new{ title = _("End of this text"), title_align = "center", width_factor = 0.7, buttons = rows }
    UIManager:show(self.end_dialog)
end

-- Settings -------------------------------------------------------------------------------

function Missal:showSettings()
    local page
    local function toggle(text, key, default, sub)
        local on = self.settings:readSetting(key)
        if on == nil then on = default end
        return { text = text, sub = sub, mark = on and "✓" or "–", callback = function()
            self.settings:saveSetting(key, not on)
            self.settings:flush()
            page:refresh()
        end }
    end
    page = UI.list{
        title = "Sursum Corda",
        on_close = function() self:refreshToday() end,
        items_func = function()
            local items = {}
            local in_book = self.ui.document and not self.is_missal_doc
            table.insert(items, { text = in_book and _("Back to my book") or _("Library (file browser)"), bold = true,
                callback = function() self:leave() end })
            local last = not in_book and G_reader_settings:readSetting("lastfile")
            if last and require("libs/libkoreader-lfs").attributes(last, "mode") == "file" and not Data:owns(last) then
                table.insert(items, { text = _("Continue my last book"), sub = last:gsub(".*/", ""):gsub("%.[^.]+$", ""), bold = true,
                    callback = function() self:switchTo(last) end })
            end
            table.insert(items, { heading = _("Settings") })
            local layout = Reader.currentLayout(self.settings)
            table.insert(items, { text = _("Text layout"), sub = LAYOUT_NAMES[layout], callback = function()
                for i, id in ipairs(Logic.LAYOUTS) do
                    if id == layout then
                        self.settings:saveSetting("layout", Logic.LAYOUTS[i % #Logic.LAYOUTS + 1])
                        self.settings:flush()
                        break
                    end
                end
                page:refresh()
            end })
            if Chant.available() then
                table.insert(items, toggle(_("Chant in the Latin Mass"), "chant", true, _("Setting and creed can be changed while reading")))
            end
            table.insert(items, toggle(_("Luminous mysteries on Thursday"), "luminous", true, _("Off: the older order of the rosary")))
            table.insert(items, toggle(_("Show this page when KOReader starts"), "show_at_start", false))
            if Net.module() then
                table.insert(items, { text = _("Save the next 14 days of readings"), sub = _("New Mass; needs Wi-Fi"),
                    callback = function() Net.saveAhead(Logic.today(), Net.AHEAD) end })
            end
            local index = Data:index("mass")
            table.insert(items, { text = _("Download and update"), sub = index and T(_("The calendar runs to %1"), tostring(index.to)) or _("Needs Wi-Fi"),
                callback = function() self:download(function() page:refresh() end) end })
            table.insert(items, { text = _("Missal folder"), sub = Data:dir() or _("not found: tap to choose"), callback = function()
                UIManager:show(require("ui/widget/pathchooser"):new{
                    select_file = false, path = Data:dir() or G_reader_settings:readSetting("home_dir") or DataStorage:getDataDir(),
                    onConfirm = function(path)
                        local old = self.settings:readSetting("missal_dir")
                        self.settings:saveSetting("missal_dir", path)
                        Data:reset()
                        if Data:dir() ~= path then
                            self.settings:saveSetting("missal_dir", old)
                            Data:reset()
                            UI.message(_("That folder has no “index” folder in it, so it is not the missal folder."))
                        end
                        self.settings:flush()
                        page:refresh()
                    end,
                })
            end })
            if index then
                table.insert(items, { note = T(_("Latin texts: %1, from %2 to %3."), tostring(index.version), tostring(index.from), tostring(index.to)) })
            end
            return items
        end,
    }
end

return Missal
