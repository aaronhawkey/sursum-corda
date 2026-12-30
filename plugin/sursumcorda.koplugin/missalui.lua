--[[ Small widget kit shared by the Today page and the lists: tappable cells and a paged list. ]]
local Blitbuffer = require("ffi/blitbuffer")
local Device = require("device")
local Font = require("ui/font")
local FrameContainer = require("ui/widget/container/framecontainer")
local CenterContainer = require("ui/widget/container/centercontainer")
local Geom = require("ui/geometry")
local GestureRange = require("ui/gesturerange")
local HorizontalGroup = require("ui/widget/horizontalgroup")
local HorizontalSpan = require("ui/widget/horizontalspan")
local IconButton = require("ui/widget/iconbutton")
local InputContainer = require("ui/widget/container/inputcontainer")
local LeftContainer = require("ui/widget/container/leftcontainer")
local LineWidget = require("ui/widget/linewidget")
local TextBoxWidget = require("ui/widget/textboxwidget")
local TextWidget = require("ui/widget/textwidget")
local UIManager = require("ui/uimanager")
local VerticalGroup = require("ui/widget/verticalgroup")
local VerticalSpan = require("ui/widget/verticalspan")
local _ = require("gettext")
local T = require("ffi/util").template
local Screen = Device.screen

local SERIF = "NotoSerif-Regular.ttf"
local SERIF_ITALIC = "NotoSerif-Italic.ttf"
local SANS = "cfont"

local UI = {
    SERIF = SERIF, SERIF_ITALIC = SERIF_ITALIC, SANS = SANS,
    GRAY = Blitbuffer.COLOR_GRAY_3,  -- secondary text: still strong on e-ink
    LINE = Blitbuffer.COLOR_GRAY_9,
    open = {}, -- our widgets now on screen, bottom first
}

function UI.px(n) return Screen:scaleBySize(n) end
local px = UI.px

function UI.face(name, size) return Font:getFace(name, size) end

function UI.show(widget)
    table.insert(UI.open, widget)
    UIManager:show(widget, "full")
end

function UI.forget(widget)
    for i = #UI.open, 1, -1 do
        if UI.open[i] == widget then table.remove(UI.open, i) end
    end
end

--- Close every page of ours. `quiet`: another screen follows at once, so skip the refresh.
function UI.closeAll(quiet)
    for i = #UI.open, 1, -1 do
        local w = UI.open[i]
        w.on_close = nil
        UIManager:close(w, not quiet and i == 1 and "full" or nil)
    end
    UI.open = {}
end

function UI.message(text, timeout)
    local InfoMessage = require("ui/widget/infomessage")
    local m = InfoMessage:new{ text = text, timeout = timeout }
    UIManager:show(m)
    return m
end

--- Run a tap's action; a mistake in it is reported instead of ending KOReader.
function UI.safely(func, ...)
    local ok, err = xpcall(func, debug.traceback, ...)
    if not ok then
        require("logger").err("Missal:", err)
        UI.message(_("Something went wrong in the missal. The details are in KOReader's log."))
    end
end

function UI.line(w, thick)
    return LineWidget:new{
        dimen = Geom:new{ w = w, h = thick or math.max(1, px(0.8)) },
        background = thick and Blitbuffer.COLOR_BLACK or UI.LINE,
    }
end

-- Wrapped text, at most `lines` lines, then an ellipsis.
function UI.box(text, face, width, lines, opts)
    opts = opts or {}
    local args = {
        text = text, face = face, width = width, alignment = opts.align or "left",
        bold = opts.bold, fgcolor = opts.color, line_height = opts.line_height or 0.15,
        bgcolor = opts.bgcolor,
    }
    local w = TextBoxWidget:new(args)
    if #w.vertical_string_list > lines then
        args.height = lines * w.line_height_px
        args.height_adjust = true
        args.height_overflow_show_ellipsis = true
        w:free(true)
        args.charlist, args.vertical_string_list = nil, nil
        w = TextBoxWidget:new{
            text = text, face = face, width = width, alignment = args.alignment, bold = opts.bold,
            fgcolor = opts.color, line_height = args.line_height, bgcolor = opts.bgcolor,
            height = args.height, height_adjust = true, height_overflow_show_ellipsis = true,
        }
    end
    return w
end

--- A heading of any length: smaller type and a third line rather than losing words.
function UI.heading(text, font, size, width, bold)
    local opts = { align = "center", bold = bold, line_height = 0.1 }
    local w = UI.box(text, Font:getFace(font, size), width, 99, opts)
    if #w.vertical_string_list <= 2 then return w end
    w:free(true)
    return UI.box(text, Font:getFace(font, size - 4), width, 3, opts)
end

-- Cell -----------------------------------------------------------------------

--- A rectangle with a title and an optional second line, tapped as a whole.
local Cell = InputContainer:extend{
    w = nil, h = nil,
    text = "", sub = nil,
    text_size = 22, sub_size = 17,
    text_face = SANS, sub_face = SANS,
    bold = false, align = "left", dim = false,
    lines = 1, -- how many lines `text` may take
    pad = nil,
    border = 0,
    callback = nil, hold_callback = nil,
}
UI.Cell = Cell

function Cell:init()
    local pad = self.pad or px(14)
    local inner_w = self.w - 2 * pad - 2 * self.border
    local color = self.dim and UI.GRAY or Blitbuffer.COLOR_BLACK
    local group = VerticalGroup:new{ align = self.align == "center" and "center" or "left" }
    local label
    if self.lines > 1 then
        local room = self.h - (self.sub and px(self.sub_size * 1.4) or 0) - (self.border > 0 and 2 * self.border + px(5) or 0)
        label = TextWidget:new{ text = self.text, face = Font:getFace(self.text_face, self.text_size), bold = self.bold,
            fgcolor = color, padding = 0, max_width = inner_w }
        if label:isTruncated() then
            local size = self.text_size
            label:free()
            -- two lines: step the size down only as far as the cell's height demands
            repeat
                label = UI.box(self.text, Font:getFace(self.text_face, size), inner_w, self.lines,
                    { bold = self.bold, color = color, line_height = 0.05, align = self.align })
                size = size - 1
                if label:getSize().h <= room or size < 15 then break end
                label:free(true)
            until false
        end
    else
        label = TextWidget:new{ text = self.text, face = Font:getFace(self.text_face, self.text_size), bold = self.bold,
            fgcolor = color, padding = 0, max_width = inner_w }
    end
    table.insert(group, label)
    if self.sub and self.sub ~= "" then
        table.insert(group, VerticalSpan:new{ width = px(1) })
        table.insert(group, TextWidget:new{ text = self.sub, face = Font:getFace(self.sub_face, self.sub_size),
            fgcolor = UI.GRAY, padding = 0, max_width = inner_w })
    end
    local dimen = Geom:new{ w = inner_w, h = self.h - 2 * self.border }
    self.frame = FrameContainer:new{
        bordersize = self.border, margin = 0, padding = 0, padding_left = pad, padding_right = pad,
        background = Blitbuffer.COLOR_WHITE, radius = self.border > 0 and px(5) or nil,
        (self.align == "center" and CenterContainer or LeftContainer):new{ dimen = dimen, group },
    }
    self[1] = self.frame
    self.dimen = Geom:new{ x = 0, y = 0, w = self.w, h = self.h }
    if self.callback or self.hold_callback then
        self.ges_events = {
            TapCell = { GestureRange:new{ ges = "tap", range = self.dimen } },
            HoldCell = { GestureRange:new{ ges = "hold", range = self.dimen } },
        }
    end
end

function Cell:onTapCell()
    if not self.callback then return end
    if not G_reader_settings:isFalse("flash_ui") then
        -- the usual KOReader button flash, so a tap is seen at once
        local d = self.dimen
        UIManager:widgetInvert(self.frame, d.x, d.y, d.w, d.h)
        UIManager:setDirty(nil, "fast", d)
        UIManager:forceRePaint()
        UIManager:yieldToEPDC()
        UIManager:widgetInvert(self.frame, d.x, d.y, d.w, d.h)
        UIManager:setDirty(nil, "ui", d)
    end
    UI.safely(self.callback)
    return true
end

function Cell:onHoldCell()
    if self.hold_callback then
        UI.safely(self.hold_callback)
        return true
    end
end

--- A full-width row: main cell and optional narrower cell(s) at the right.
function UI.row(width, h, main, ...)
    local g = HorizontalGroup:new{ align = "center" }
    local rights, used = { ... }, 0
    local sep = math.max(1, px(0.8))
    for __, r in ipairs(rights) do used = used + r.w + sep end
    local edge = #rights > 0 and px(8) or 0 -- keeps the right cell within the rule lines
    main.w, main.h = width - used - edge, h
    table.insert(g, Cell:new(main))
    for __, r in ipairs(rights) do
        r.h = h
        r.pad = r.pad or px(6)
        r.align = r.align or "center"
        table.insert(g, LineWidget:new{ dimen = Geom:new{ w = sep, h = math.floor(h * 0.56) }, background = UI.LINE })
        table.insert(g, Cell:new(r))
    end
    if edge > 0 then table.insert(g, HorizontalSpan:new{ width = edge }) end
    return g
end

function UI.icon(name, callback, parent, size)
    local s = px(size or 26)
    local pad = math.floor((px(54) - s) / 2)
    return IconButton:new{
        icon = name, width = s, height = s, padding = pad,
        callback = function() UI.safely(callback) end, show_parent = parent, allow_flash = false,
    }
end

--- left icon | centred title (tappable) | right icons, always 54 units high
function UI.titlebar(parent, opts)
    local width = opts.width or Screen:getWidth()
    local h = px(54)
    local g = HorizontalGroup:new{ align = "center" }
    local left, right, used = opts.left or {}, opts.right or {}, 0
    -- keep the title centred when the sides differ
    local n = math.max(#left, #right)
    for i = 1, n do
        if left[i] then
            table.insert(g, UI.icon(left[i][1], left[i][2], parent))
        else
            table.insert(g, HorizontalSpan:new{ width = h })
        end
        used = used + 2 * h
    end
    table.insert(g, Cell:new{
        w = width - used, h = h, text = opts.title, align = "center", bold = true, pad = px(4),
        text_size = opts.size or 21, lines = 2, callback = opts.callback,
    })
    for i = n, 1, -1 do
        if right[i] then
            table.insert(g, UI.icon(right[i][1], right[i][2], parent))
        else
            table.insert(g, HorizontalSpan:new{ width = h })
        end
    end
    return g
end

-- ListPage -------------------------------------------------------------------

--[[ Items: { text=, sub=, callback=, hold_callback=, mark= (right-hand glyph), mark_callback= }
     or { heading = "..." } or { note = "..." } or { field = "...", callback= } (search box). `items_func` is called again on refresh. ]]
local ListPage = InputContainer:extend{
    title = "",
    items_func = nil,
    search_callback = nil,
    on_close = nil,
    page = 1,
    row_h = nil,
    covers_fullscreen = true,
}
UI.ListPage = ListPage

function ListPage:init()
    self:build()
    if Device:hasKeys() then
        self.key_events = {
            Close = { { Device.input.group.Back } },
            NextPage = { { Device.input.group.PgFwd } },
            PrevPage = { { Device.input.group.PgBack } },
        }
    end
end

function ListPage:makeItem(item, w)
    if item.heading then
        local h = px(46)
        return LeftContainer:new{
            dimen = Geom:new{ w = w, h = h },
            HorizontalGroup:new{
                HorizontalSpan:new{ width = px(14) },
                TextWidget:new{ text = item.heading, face = Font:getFace(SERIF_ITALIC, 20), fgcolor = UI.GRAY, max_width = w - px(28) },
            },
        }, h
    elseif item.note then
        local box = UI.box(item.note, Font:getFace(SANS, 20), w - px(28), 14, { line_height = 0.3 })
        local h = box:getSize().h + px(24)
        return CenterContainer:new{ dimen = Geom:new{ w = w, h = h }, box }, h
    end
    if item.field then -- looks like a search box
        return CenterContainer:new{ dimen = Geom:new{ w = w, h = px(68) },
            Cell:new{ w = w - px(28), h = px(50), border = math.max(1, px(1.5)), text = item.field, text_size = 21, dim = true,
                callback = item.callback } }, px(68)
    end
    local h = px(62)
    local right
    if item.mark then
        right = { w = px(66), text = item.mark, text_size = 26, callback = item.mark_callback }
    end
    return UI.row(w, h, {
        text = item.text, sub = item.sub, lines = 2, dim = item.dim, bold = item.bold,
        callback = item.callback, hold_callback = item.hold_callback,
    }, right), h
end

function ListPage:build()
    if self[1] then self[1]:free() end
    local W, H = Screen:getWidth(), Screen:getHeight()
    self.dimen = Geom:new{ x = 0, y = 0, w = W, h = H }
    self.ges_events = { Swipe = { GestureRange:new{ ges = "swipe", range = self.dimen } } }
    self.items = self.items_func()
    local side = px(10)
    local w = W - 2 * side
    local bar = UI.titlebar(self, {
        title = type(self.title) == "function" and self.title() or self.title,
        left = { { "chevron.left", function() self:onClose() end } },
        right = { self.search_callback and { "appbar.search", self.search_callback } or nil },
    })
    local bar_h, foot_h = px(54), px(54)
    local top = px(6)
    local room = H - bar_h - foot_h - top - px(6)

    -- split into pages by height; a heading never ends a page
    local pages, cur, used = {}, {}, 0
    for i, item in ipairs(self.items) do
        local widget, h = self:makeItem(item, w)
        h = h + 1
        local need = item.heading and h + px(62) or h
        if used + need > room and #cur > 0 then
            table.insert(pages, cur)
            cur, used = {}, 0
        end
        -- only keep widgets of the page shown; others are measured and dropped
        table.insert(cur, { widget = widget, rule = not item.heading and not item.field and self.items[i + 1] ~= nil and not self.items[i + 1].heading })
        used = used + h
    end
    if #cur > 0 then table.insert(pages, cur) end
    self.pages = math.max(1, #pages)
    self.page = math.max(1, math.min(self.page, self.pages))

    local body = VerticalGroup:new{ align = "center" }
    for n, page in ipairs(pages) do
        for __, it in ipairs(page) do
            if n == self.page then
                table.insert(body, it.widget)
                if it.rule then table.insert(body, UI.line(w - px(28))) else table.insert(body, VerticalSpan:new{ width = 1 }) end
            else
                it.widget:free()
            end
        end
    end
    local fill = H - bar_h - foot_h - top - px(2) - body:getSize().h
    local foot = VerticalSpan:new{ width = foot_h }
    if self.pages > 1 then
        local third = math.floor(w / 3)
        foot = HorizontalGroup:new{
            Cell:new{ w = third, h = foot_h, text = self.page > 1 and _("‹ Back") or "", align = "center", text_size = 20,
                callback = self.page > 1 and function() self:onPrevPage() end or nil },
            Cell:new{ w = third, h = foot_h, text = T(_("%1 of %2"), self.page, self.pages), align = "center", text_size = 18, dim = true },
            Cell:new{ w = third, h = foot_h, text = self.page < self.pages and _("More ›") or "", align = "center", text_size = 20,
                callback = self.page < self.pages and function() self:onNextPage() end or nil },
        }
    end
    self[1] = FrameContainer:new{
        bordersize = 0, padding = 0, margin = 0, background = Blitbuffer.COLOR_WHITE,
        width = W, height = H,
        VerticalGroup:new{
            align = "center",
            bar, UI.line(W, px(1.2)),
            VerticalSpan:new{ width = top }, body, VerticalSpan:new{ width = math.max(0, fill) },
            foot,
        },
    }
end

function ListPage:refresh()
    self:build()
    UIManager:setDirty(self, "ui")
end

function ListPage:onNextPage()
    if self.page < self.pages then
        self.page = self.page + 1
        self:refresh()
    end
    return true
end

function ListPage:onPrevPage()
    if self.page > 1 then
        self.page = self.page - 1
        self:refresh()
    end
    return true
end

function ListPage:onSwipe(_, ges)
    if ges.direction == "west" then return self:onNextPage() end
    if ges.direction == "east" then return self:onPrevPage() end
    return true
end

function ListPage:onClose()
    UIManager:close(self, "ui")
    if self.on_close then self.on_close() end
    return true
end

function ListPage:onCloseWidget()
    UI.forget(self)
    if self[1] then self[1]:free() end
end

function ListPage:onScreenResize()
    self:refresh()
end
ListPage.onSetRotationMode = function(self)
    UIManager:nextTick(function() if UIManager:isWidgetShown(self) then self:refresh() end end)
end

function UI.list(opts)
    local page = ListPage:new(opts)
    UI.show(page)
    return page
end

return UI
