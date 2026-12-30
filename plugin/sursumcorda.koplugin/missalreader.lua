--[[ What happens while one of the missal's own texts is open in KOReader's reader:
     header bar, layout CSS, shared reading settings, position memory, and no traces
     (no history entry, no .sdr folder, no statistics, no progress sync). Other books are never touched. ]]
local Blitbuffer = require("ffi/blitbuffer")
local Data = require("missaldata")
local Device = require("device")
local Font = require("ui/font")
local Logic = require("missallogic")
local TextWidget = require("ui/widget/textwidget")
local UI = require("missalui")
local UIManager = require("ui/uimanager")
local logger = require("logger")
local util = require("util")
local _ = require("gettext")
local Screen = Device.screen

local Reader = {
    ctx = nil, -- what is open: { kind=, date=, id=, title=, file=(abs), base=(rel), key= }
    RESUME = 6 * 3600, -- a text reopened within this time opens where it was left
    KEEP = 12, -- positions remembered
}

local HEADER = 34

local function noop() end

--- Keep our files out of the History list (and so "last book" stays the user's book).
-- Everything else goes straight through to KOReader's own functions.
function Reader.patchHistory()
    local ReadHistory = require("readhistory")
    if ReadHistory._missal_patched then return end
    ReadHistory._missal_patched = true
    local addItem, updateLastBookTime = ReadHistory.addItem, ReadHistory.updateLastBookTime
    ReadHistory.addItem = function(self, file, ...)
        if Data:owns(file) then return end
        return addItem(self, file, ...)
    end
    -- called when a document closes; it stamps the newest history entry, which is not ours
    ReadHistory.updateLastBookTime = function(self, ...)
        local ui = require("apps/reader/readerui").instance
        if ui and ui.document and Data:owns(ui.document.file) then return end
        return updateLastBookTime(self, ...)
    end
end

function Reader.currentLayout(settings)
    local layout = settings:readSetting("layout")
    return Logic.LAYOUT_CSS[layout] and layout or "side"
end

--- Before the reader reads the document's settings: prepare this one instance.
function Reader.attach(plugin, doc_settings)
    local ui, settings = plugin.ui, plugin.settings
    plugin.is_missal_doc = true

    -- One set of reading settings (font, size, margins) for all missal texts
    for k, v in pairs(settings:readSetting("reader") or {}) do
        doc_settings.data[k] = type(v) == "table" and util.tableDeepCopy(v) or v
    end
    doc_settings.data.copt_embedded_css = 1 -- the texts rely on their own styles
    -- "legacy" rendering cannot do columns, and drops text from them
    if doc_settings.data.copt_block_rendering_mode == 0 or not doc_settings.data.copt_block_rendering_mode
        and G_reader_settings:readSetting("copt_block_rendering_mode") == 0 then
        doc_settings.data.copt_block_rendering_mode = 3
    end
    doc_settings.flush = function(ds)
        local keep = {}
        for k, v in pairs(ds.data) do
            if k:sub(1, 5) == "copt_" or k == "font_face" or k == "font_family_fonts" or k == "style_tweaks" then
                keep[k] = type(v) == "table" and util.tableDeepCopy(v) or v
            end
        end
        settings:saveSetting("reader", keep)
        settings:flush()
    end

    -- Layout: our CSS after the user's own style tweaks
    if ui.styletweak then
        local getCssText = ui.styletweak.getCssText
        ui.styletweak.getCssText = function(tweak)
            return (getCssText(tweak) or "") .. "\n" .. Logic.LAYOUT_CSS[Reader.currentLayout(settings)]
        end
    end
    -- Room for the header bar, whatever top margin is chosen
    if ui.typeset then
        local onSetPageMargins = ui.typeset.onSetPageMargins
        ui.typeset.onSetPageMargins = function(typeset, margins, ...)
            margins = { margins[1], math.max(margins[2], HEADER + 4), margins[3], margins[4] }
            return onSetPageMargins(typeset, margins, ...)
        end
    end
    -- No statistics or progress sync for these
    if ui.statistics then ui.statistics.onReaderReady = noop end
    if ui.kosync then ui.kosync.onReaderReady = noop end
    if ui.status then
        ui.status.onEndOfBook = function()
            plugin:showEndDialog()
            return true
        end
    end
end

-- Header bar -----------------------------------------------------------------

local Header = { height = HEADER }

function Header:paintTo(bb, x, y)
    local W, h = Screen:getWidth(), UI.px(HEADER)
    bb:paintRect(x, y, W, h, Blitbuffer.COLOR_WHITE)
    local face = Font:getFace("cfont", 18)
    local pad = UI.px(12)
    local function draw(text, max_width, place)
        local t = TextWidget:new{ text = text, face = face, max_width = max_width, padding = 0, fgcolor = UI.GRAY }
        local size = t:getSize()
        t:paintTo(bb, x + place(size.w), y + math.floor((h - size.h) / 2))
        t:free()
        return size.w
    end
    local lw = draw(_("‹ Today"), nil, function() return pad end)
    local rw = draw(_("Options"), nil, function(w) return W - pad - w end)
    local room = W - 2 * math.max(lw, rw) - 4 * pad
    local ok, title = pcall(function()
        return self.ui.toc and self.ui.toc:getTocTitleByPage(self.ui:getCurrentPage())
    end)
    if ok and title and title ~= "" and room > UI.px(60) then
        draw(title, room, function(w) return math.floor((W - w) / 2) end)
    end
    bb:paintRect(x + pad, y + h - 1, W - 2 * pad, math.max(1, UI.px(0.6)), UI.LINE)
end

function Reader.setupHeader(plugin)
    local ui = plugin.ui
    ui.view:registerViewModule("missal_header", setmetatable({ ui = ui }, { __index = Header }))
    if not Device:isTouchDevice() then return end
    local overrides = {
        "tap_forward", "tap_backward", "readermenu_tap", "readermenu_ext_tap",
        "tap_top_left_corner", "tap_top_right_corner", "tap_link", "readerhighlight_tap",
    }
    -- a little taller than it looks, to be easy to hit
    local ratio_h = math.min(0.09, UI.px(HEADER + 10) / Screen:getHeight())
    local function zone(id, rx, rw, handler)
        return { id = id, ges = "tap", overrides = overrides, handler = handler,
            screen_zone = { ratio_x = rx, ratio_y = 0, ratio_w = rw, ratio_h = ratio_h } }
    end
    ui:registerTouchZones{
        zone("missal_header_today", 0, 0.27, function() plugin:onMissalToday(true) return true end),
        zone("missal_header_toc", 0.27, 0.46, function()
            ui:handleEvent(require("ui/event"):new("ShowToc"))
            return true
        end),
        zone("missal_header_options", 0.73, 0.27, function() plugin:showOptions() return true end),
    }
end

-- Position memory -------------------------------------------------------------

--- `variant` changes with layout or chant: then only section and share of it are reliable.
local function variant(layout, ctx)
    return layout .. "|" .. ctx.file
end

function Reader.savePosition(plugin)
    local ui, ctx = plugin.ui, Reader.ctx
    if not (ctx and ctx.key and ui.document and ui.rolling and ui.document.file == ctx.file) then return end
    local page, pages = ui:getCurrentPage(), ui.document:getPageCount()
    -- the layout setting may already have been changed for the next opening
    local pos = { key = ctx.key, time = os.time(), variant = variant(plugin.layout_at_open or "side", ctx) }
    pos.xp = ui.rolling.xpointer
    pos.share = pages > 1 and (page - 1) / (pages - 1) or 0
    pos.at_end = pages > 1 and page >= pages
    local toc = ui.toc and ui.toc.toc
    local index = ui.toc and ui.toc:getTocIndexByPage(page)
    local anchor = plugin.anchor
    if anchor and anchor.page == page then
        -- not moved since the last change of layout or chant: keep the exact place, or it would creep
        pos.section, pos.section_title, pos.within = anchor.section, anchor.title, anchor.within
    elseif index and toc[index] then
        local start = toc[index].page
        local stop = toc[index + 1] and toc[index + 1].page or pages + 1
        pos.section = index
        pos.section_title = toc[index].title
        pos.within = stop > start and math.max(0, page - start) / (stop - start) or 0
    end
    local list = plugin.settings:readSetting("positions") or {}
    for i = #list, 1, -1 do
        if list[i].key == ctx.key then table.remove(list, i) end
    end
    table.insert(list, 1, pos)
    while #list > Reader.KEEP do table.remove(list) end
    plugin.settings:saveSetting("positions", list)
end

function Reader.restorePosition(plugin)
    local ui, ctx = plugin.ui, Reader.ctx
    if not (ctx and ctx.key and ui.rolling and ui.document.file == ctx.file) then return end
    for __, pos in ipairs(plugin.settings:readSetting("positions") or {}) do
        if pos.key == ctx.key then
            local age = os.time() - (pos.time or 0)
            if age < 0 or age > Reader.RESUME or pos.at_end then return end
            if pos.variant == variant(Reader.currentLayout(plugin.settings), ctx) and pos.xp and ui.document:isXPointerInDocument(pos.xp) then
                ui.rolling:onGotoXPointer(pos.xp)
                return
            end
            ui.toc:fillToc()
            local toc, pages = ui.toc.toc, ui.document:getPageCount()
            local index = pos.section
            if not (index and toc[index] and toc[index].title == pos.section_title) then
                index = nil
                for i, t in ipairs(toc) do
                    if t.title == pos.section_title then index = i break end
                end
            end
            local page
            if index then
                local start = toc[index].page
                local stop = toc[index + 1] and toc[index + 1].page or pages + 1
                page = math.min(pages, start + math.floor(math.max(0, stop - start) * (pos.within or 0)))
                plugin.anchor = { page = page, section = index, title = pos.section_title, within = pos.within }
            else
                page = 1 + math.floor((pages - 1) * (pos.share or 0) + 0.5)
            end
            if page > 1 then ui.rolling:onGotoPage(math.min(page, pages)) end
            return
        end
    end
end

function Reader.ready(plugin)
    plugin.layout_at_open = Reader.currentLayout(plugin.settings)
    Reader.setupHeader(plugin)
    local ok, err = pcall(Reader.restorePosition, plugin)
    if not ok then logger.warn("Missal: position not restored:", err) end
end

return Reader
