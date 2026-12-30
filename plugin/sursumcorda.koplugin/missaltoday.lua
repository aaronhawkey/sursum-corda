--[[ The Today page. ]]
local Blitbuffer = require("ffi/blitbuffer")
local Data = require("missaldata")
local Device = require("device")
local Font = require("ui/font")
local FrameContainer = require("ui/widget/container/framecontainer")
local Geom = require("ui/geometry")
local GestureRange = require("ui/gesturerange")
local HorizontalGroup = require("ui/widget/horizontalgroup")
local HorizontalSpan = require("ui/widget/horizontalspan")
local InputContainer = require("ui/widget/container/inputcontainer")
local LineWidget = require("ui/widget/linewidget")
local Get = require("missalget")
local Logic = require("missallogic")
local Net = require("missalnet")
local UI = require("missalui")
local UIManager = require("ui/uimanager")
local VerticalGroup = require("ui/widget/verticalgroup")
local VerticalSpan = require("ui/widget/verticalspan")
local datetime = require("datetime")
local _ = require("gettext")
local T = require("ffi/util").template
local Screen = Device.screen
local px = UI.px
local str, tbl = Data.str, Data.tbl

local Today = InputContainer:extend{
    name = "missal_today",
    plugin = nil,
    date = nil,
    covers_fullscreen = true,
}

local WEEKDAYS = { "Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday" }

function Today.longDate(date, with_year)
    local y, m, d = Logic.parse(date)
    if not y then return tostring(date) end
    local month = datetime.longMonthTranslation[os.date("%B", os.time{ year = 2024, month = m, day = 1, hour = 12 })]
        or os.date("%B", os.time{ year = 2024, month = m, day = 1, hour = 12 })
    local text = T(_("%1 %2 %3"), _(WEEKDAYS[Logic.weekday(date)]), d, month)
    if with_year or y ~= tonumber(os.date("%Y")) then text = text .. " " .. y end
    return text
end

function Today:init()
    self.real_today = Logic.today()
    self.date = Logic.parse(self.date) and self.date or self.real_today
    self:build()
    if Device:hasKeys() then
        self.key_events = { Close = { { Device.input.group.Back } } }
    end
    self:startTopUp()
end

function Today:startTopUp()
    Net.topUp(self.real_today, function() return not self.closed end, function(date)
        if date == self.date and not self.closed then self:refresh() end
    end)
end

function Today:titleBlock(w)
    local g = VerticalGroup:new{ align = "center" }
    local function add(widget, space)
        table.insert(g, widget)
        table.insert(g, VerticalSpan:new{ width = px(space or 3) })
    end
    local function message(title, text)
        add(UI.box(title, Font:getFace(UI.SERIF, 25), w, 2, { align = "center", bold = true }), 8)
        add(UI.box(text, Font:getFace(UI.SANS, 18), w, 9, { align = "center", line_height = 0.3 }))
    end

    if self.date ~= self.real_today then
        local diff = Logic.dayNumber(self.date) - Logic.dayNumber(self.real_today)
        local text = diff == 1 and _("Tomorrow") or diff == -1 and _("Yesterday")
            or diff > 1 and T(_("In %1 days"), diff) or T(_("%1 days ago"), -diff)
        add(UI.Cell:new{
            w = math.min(w, px(320)), h = px(42), align = "center", border = math.max(1, px(1)), text_size = 18,
            text = text .. "  ·  " .. _("Back to today"),
            callback = function() self:go(self.real_today) end,
        }, 8)
    end

    if not Data:dir() then
        message(_("Welcome to Sursum Corda"),
            _("The texts are not on this device yet. Tap below to download them over Wi-Fi; after that everything here works offline.\n\nIf you copied the missal folder yourself, choose it in the menu at the top left."))
        return g
    end
    local day, err, from, to = Data:massDay(self.date)
    if not day then
        -- the Office may still know the day's name
        day = Data:hourDay(self.date)
        if day then
            err = nil
        elseif err == "range" then
            message(_("Nothing for this day"), T(_("The missal on this device runs from %1 to %2.\nPrayers and devotionals still work."),
                tostring(from), tostring(to)))
        elseif err == "damaged" then
            message(_("The missal data is damaged"), _("The file index/mass.json cannot be read. Download it again from the menu at the top left."))
        else
            message(_("No Mass texts yet"), _("The file index/mass.json is not in the missal folder. Download it from the menu at the top left."))
        end
    end
    if day then
        local title, title_en = str(day.title), str(day.title_en)
        add(UI.heading(title or title_en or _("Feria"), UI.SERIF, 26, w, true), 4)
        if title and title_en and title_en ~= title then
            add(UI.heading(title_en, UI.SERIF_ITALIC, 21, w), 6)
        end
        local meta = {}
        for __, key in ipairs{ "rank", "color", "season" } do
            if str(day[key]) then table.insert(meta, day[key]) end
        end
        if #meta > 0 then
            add(UI.box(table.concat(meta, "  ·  "), Font:getFace(UI.SANS, 18), w, 2, { align = "center", color = UI.GRAY }))
        end
        local comm = tbl(day.commemorations)
        if #comm > 0 then
            for i, c in ipairs(comm) do comm[i] = tostring(c) end
            add(UI.box(T(_("Commemoration: %1"), table.concat(comm, "; ")), Font:getFace(UI.SANS, 17), w, 2,
                { align = "center", color = UI.GRAY }))
        end
    end
    return g
end

--- The rows, top to bottom: each a function of (width, height).
function Today:rows()
    local p, date = self.plugin, self.date
    local rows = {}
    local function row(main, right) table.insert(rows, { main = main, right = right }) end
    local function side(text, cb) return { w = px(120), text = text, text_size = 18, callback = cb } end

    if not Data:dir() then
        row{ text = _("Download the missal"), sub = _("About 70 MB; needs Wi-Fi once"), bold = true, callback = function() p:download() end }
        return rows
    end
    local left = Get.daysLeft(self.real_today)
    if left and left < Get.REMIND then
        row{ text = _("Get the new calendar"), bold = true, callback = function() p:download() end,
            sub = left < 0 and _("The one on this device has ended") or T(_("The one on this device ends in %1 days"), left) }
    end

    -- Latin Mass
    local day, merr = Data:massDay(date)
    local masses = day and tbl(day.masses) or {}
    local extras = Data:extras()
    if #masses > 0 or #extras > 0 then
        local sub
        if #masses == 1 then
            sub = str(masses[1].label)
            if not sub or sub == "Mass" or sub == str(day.title) then sub = _("The whole rite with today's parts") end
        elseif #masses > 1 then
            local names = {}
            for __, m in ipairs(masses) do table.insert(names, str(m.label) or m.id) end
            sub = table.concat(names, ", ")
        else
            sub = _("No Mass of the day; votive and other Masses")
        end
        row({ text = #masses > 1 and T(_("Latin Mass (%1)"), #masses) or _("Latin Mass"), sub = sub, bold = true,
            callback = function() p:openMass(date) end },
            #masses > 0 and #extras > 0 and side(_("Others"), function() p:showMasses(date) end) or nil)
    end

    if Data:dir() and (merr == "damaged" or merr == "missing") then
        row({ text = _("Latin Mass"), dim = true, callback = function() p:complain("mass") end,
            sub = merr == "damaged" and _("The file index/mass.json is damaged") or _("The file index/mass.json is missing") })
    end

    -- New Mass
    if Net.module() and Data:dir() then
        local list = Net.list(date)
        row({ text = _("New Mass readings"), bold = true,
            sub = #list > 1 and T(_("%1 sets of readings"), #list) or #list == 1 and list[1].label or _("Not saved yet: needs Wi-Fi"),
            callback = function() p:openNewMass(date) end },
            side(_("Save ahead"), function()
                Net.saveAhead(self.real_today, Net.AHEAD, function() if not self.closed then self:refresh() end end)
            end))
    end

    -- Hours
    local hours = Data:hourList()
    if #hours > 0 then
        local i, offset = Logic.suggestHour(hours, os.date("%H:%M"))
        local hour, hour_date = hours[i], date
        if date == self.real_today then hour_date = Logic.addDays(date, offset) end
        local label = str(hour.label) or hour.id
        local sub = str(hour.label_la)
        if date == self.real_today then
            sub = offset == 0 and (sub and T(_("%1  ·  the hour for now"), sub) or _("The hour for now")) or _("Yesterday's, until morning")
        end
        row({ text = label, sub = sub, bold = true, dim = not Data:hourFile(hour_date, hour.id),
            callback = function() p:openHour(hour_date, hour.id) end },
            side(_("All hours"), function() p:showHours(date) end))
    end

    -- Rosary | Prayers, side by side
    local prayers, perr = Data:prayers()
    if #prayers > 0 then
        local season = day and str(day.season)
        local mystery = Logic.mysteries(date, p.settings:nilOrTrue("luminous"), season)
        local MYSTERY = { joyful = _("Joyful mysteries"), sorrowful = _("Sorrowful mysteries"),
            glorious = _("Glorious mysteries"), luminous = _("Luminous mysteries") }
        local _guide, rosary = Data:rosary(mystery)
        local pair = {}
        if #rosary > 0 then
            table.insert(pair, { text = _("Rosary"), sub = MYSTERY[mystery], bold = true, callback = function() p:openRosary(date) end,
                hold_callback = function() p:openRosary(date, true) end })
        end
        table.insert(pair, { text = _("Prayers"), sub = _("Search and browse"), bold = true, callback = function() p:showPrayers() end })
        table.insert(rows, { pair = pair })
    elseif perr == "damaged" then
        row({ text = _("Prayers"), sub = _("The file index/prayers.json is damaged"), dim = true })
    end

    -- Devotionals
    if Data:dir() then
        local devs = Data:devotionals(date)
        local chosen = devs[1]
        for __, d in ipairs(devs) do
            if d.dev.id == p.settings:readSetting("devotional") then chosen = d end
        end
        if chosen then
            row({ text = str(chosen.dev.title) or _("Devotional"), sub = str(chosen.entry.title), bold = true,
                callback = function() p:openDevotional(chosen, date) end },
                side(_("More"), function() p:showDevotionals(date) end))
        else
            row({ text = _("My devotionals"), sub = _("Books in the folder missal/my-devotionals"), bold = true,
                callback = function() p:showDevotionals(date) end })
        end
    end
    return rows
end

function Today:build()
    if self[1] then self[1]:free() end
    local W, H = Screen:getWidth(), Screen:getHeight()
    self.dimen = Geom:new{ x = 0, y = 0, w = W, h = H }
    self.ges_events = { Swipe = { GestureRange:new{ ges = "swipe", range = self.dimen } } }
    local w = W - 2 * px(10)
    local p = self.plugin

    local bar = UI.titlebar(self, {
        title = Today.longDate(self.date),
        left = { { "appbar.menu", function() p:showSettings() end }, { "chevron.left", function() self:step(-1) end } },
        right = { { "close", function() self:leave() end }, { "chevron.right", function() self:step(1) end } },
        callback = function() self:pickDate() end,
    })
    local title = self:titleBlock(W - 2 * px(26))
    local rows = self:rows()
    local pins = p:pinnedPrayers()

    local top_pad, title_pad = px(14), px(12)
    local used = px(54) + px(2) + top_pad + title:getSize().h + title_pad
    local pin_head, pin_h = px(40), px(50)
    local pin_rows = math.min(math.ceil(#pins / 2), 5)
    local room = H - used - px(8)
    local n = math.max(1, #rows)
    -- rows shrink a little before pinned prayers are dropped
    local row_h
    repeat
        local pins_h = pin_rows > 0 and pin_head + pin_rows * pin_h or 0
        row_h = math.min(px(80), math.floor((room - pins_h) / n) - 2)
        if row_h >= px(60) or pin_rows == 0 then break end
        pin_rows = pin_rows - 1
    until false
    row_h = math.max(px(48), row_h)

    local body = VerticalGroup:new{ align = "center" }
    table.insert(body, bar)
    table.insert(body, UI.line(W, px(1.2)))
    table.insert(body, VerticalSpan:new{ width = top_pad })
    table.insert(body, title)
    table.insert(body, VerticalSpan:new{ width = title_pad })
    local rule_w = w - px(28)
    for i, r in ipairs(rows) do
        table.insert(body, UI.line(rule_w))
        if r.pair then
            local half = math.floor(w / #r.pair)
            local g = HorizontalGroup:new{ align = "center" }
            for j, c in ipairs(r.pair) do
                if j > 1 then
                    table.insert(g, LineWidget:new{ dimen = Geom:new{ w = 1, h = math.floor(row_h * 0.56) }, background = UI.LINE })
                end
                c.w, c.h = half, row_h
                table.insert(g, UI.Cell:new(c))
            end
            table.insert(body, g)
        else
            table.insert(body, UI.row(w, row_h, r.main, r.right))
        end
        if i == #rows then table.insert(body, UI.line(rule_w)) end
    end

    if pin_rows > 0 then
        local shown = math.min(#pins, pin_rows * 2)
        table.insert(body, HorizontalGroup:new{
            align = "center",
            UI.Cell:new{ w = w, h = pin_head, text = _("★  Pinned prayers"), text_face = UI.SANS, text_size = 18, dim = true,
                callback = function() p:showPrayers() end },
        })
        local gap = px(8)
        local half = math.floor((w - px(28) - gap) / 2)
        for i = 1, shown, 2 do
            local g = HorizontalGroup:new{ align = "center" }
            for j = i, i + 1 do
                local pr = pins[j]
                if pr and j <= shown then
                    if j == shown and #pins > shown then
                        table.insert(g, UI.Cell:new{ w = half, h = pin_h - px(6), border = math.max(1, px(1)), pad = px(8), align = "center",
                            text = T(_("%1 more…"), #pins - shown + 1), text_size = 19, callback = function() p:showPrayers() end })
                    else
                        table.insert(g, UI.Cell:new{ w = half, h = pin_h - px(6), border = math.max(1, px(1)), pad = px(8), align = "center",
                            text = pr.title, text_size = 19, lines = 2,
                            callback = function() p:openPrayer(pr) end,
                            hold_callback = function() p:prayerDialog(pr, function() self:refresh() end) end })
                    end
                else
                    table.insert(g, HorizontalSpan:new{ width = half })
                end
                if j == i then table.insert(g, HorizontalSpan:new{ width = gap }) end
            end
            table.insert(body, g)
            table.insert(body, VerticalSpan:new{ width = px(6) })
        end
    elseif #Data:prayers() > 0 and #pins == 0 and room - n * row_h > px(60) then
        table.insert(body, VerticalSpan:new{ width = px(12) })
        table.insert(body, UI.box(_("Tap the star beside a prayer to pin it here."), Font:getFace(UI.SANS, 17), w - px(28), 2,
            { align = "center", color = UI.GRAY }))
    end

    self[1] = FrameContainer:new{
        bordersize = 0, padding = 0, margin = 0, background = Blitbuffer.COLOR_WHITE,
        width = W, height = H, body,
    }
end

function Today:refresh()
    if self.closed then return end
    self:build()
    UIManager:setDirty(self, "ui")
end

function Today:go(date)
    if not Logic.parse(date) then return end
    self.date = date
    self:build()
    UIManager:setDirty(self, "partial")
end

function Today:step(n) self:go(Logic.addDays(self.date, n)) end

function Today:pickDate()
    local ButtonDialog = require("ui/widget/buttondialog")
    local dialog
    local function choose(text, date)
        return { text = text, callback = function() UIManager:close(dialog) self:go(date) end }
    end
    local wd = Logic.weekday(self.real_today)
    local sunday = Logic.addDays(self.real_today, wd == 1 and 7 or 8 - wd)
    dialog = ButtonDialog:new{
        title = Today.longDate(self.date, true), title_align = "center",
        buttons = {
            { choose(_("Today"), self.real_today), choose(_("Tomorrow"), Logic.addDays(self.real_today, 1)) },
            { choose(T(_("Next Sunday, %1"), Today.longDate(sunday):gsub("^%S+ ", "")), sunday) },
            { { text = _("Pick a date…"), callback = function()
                UIManager:close(dialog)
                local y, m, d = Logic.parse(self.date)
                UIManager:show(require("ui/widget/datetimewidget"):new{
                    year = y, month = m, day = d,
                    title_text = _("Go to date"), ok_text = _("Go"),
                    callback = function(t)
                        -- 31 February and the like: use the last day of that month
                        local day = t.day
                        while day > 28 and not Logic.parse(Logic.format(t.year, t.month, day)) do day = day - 1 end
                        self:go(Logic.format(t.year, t.month, day))
                    end,
                })
            end } },
        },
    }
    UIManager:show(dialog)
end

function Today:onSwipe(_, ges)
    if ges.direction == "west" then self:step(1) elseif ges.direction == "east" then self:step(-1) end
    return true
end

-- After sleep, or on a page left open past midnight: follow the clock, unless another day was chosen.
function Today:onResume()
    local now = Logic.today()
    if now ~= self.real_today and self.date == self.real_today then self.date = now end
    self.real_today = now
    self:refresh()
    self:startTopUp()
end

function Today:onNetworkConnected() self:startTopUp() end

-- X: leave the missal. Over an ordinary book that means back to the book, over one of our texts the library.
function Today:leave() self.plugin:leave() end

function Today:onClose()
    UI.forget(self)
    UIManager:close(self, "ui")
    return true
end

function Today:onCloseWidget()
    self.closed = true
    UI.forget(self)
    if self[1] then self[1]:free() end
end

function Today:onScreenResize() self:refresh() end
function Today:onSetRotationMode()
    UIManager:nextTick(function() self:refresh() end)
end

return Today
