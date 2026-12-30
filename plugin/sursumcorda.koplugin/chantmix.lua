--[[--
Writes a copy of a Mass EPUB with chant put in at its <!--chant:SLOT--> markers.

    local ok, err = chantmix.compose(base_epub, out_epub, choices, chant_index, missal_dir)

choices maps a slot to a fragment id: { introit = "p0132", kyrie = "k08", credo = "c1", ... }.
If a Mass has the same slot more than once (Ember days have several graduals), the second is
"gradual#2" and so on. chant_index is the decoded index/chant.json.

Returns true, or nil and a message. The output appears only when it is complete, so on nil just
open the base EPUB. A chosen fragment that is unknown or whose files are missing is skipped (the
sung text stays on the page). No UI code here, so it also runs outside KOReader in the tests.
]]

local Archiver = require("ffi/archiver")

local chantmix = {}

-- The PNGs are drawn 990px wide so that they are shown 1:1 on a 1072px screen: crengine scales images
-- by nearest neighbour, which would mangle the staff lines. So no width is set, only a limit.
local CSS = [[
<style type="text/css">
div.chant { margin: 0.2em 0 0.7em; padding: 0; text-align: left; }
p.chantname { font-size: 0.8em; font-style: italic; text-align: center; text-indent: 0; margin: 0 0 0.2em; page-break-after: avoid; }
div.staff { margin: 0 0 0.3em; padding: 0; text-align: left; text-indent: 0; line-height: 1; page-break-inside: avoid; }
div.staff img { max-width: 100%; margin: 0; padding: 0; }
</style>
]]

local function esc(s)
    return (tostring(s):gsub("[&<>\"]", { ["&"] = "&amp;", ["<"] = "&lt;", [">"] = "&gt;", ['"'] = "&quot;" }))
end

local function readFile(path)
    local f = io.open(path, "rb")
    if not f then return end
    local s = f:read("*a")
    f:close()
    return s
end

-- libarchive's close result is not reported by KOReader's Writer, so a full disk would go unnoticed.
-- Check the zip's own end record: entry count, and that the directory ends where the file does.
local function zipComplete(path, entries)
    local f = io.open(path, "rb")
    if not f then return false end
    local size = f:seek("end")
    if not size or size < 22 then f:close() return false end
    f:seek("set", size - 22)
    local e = f:read(22)
    f:close()
    if not e or #e ~= 22 or e:sub(1, 4) ~= "PK\5\6" then return false end
    local function u(at, n)
        local v = 0
        for i = n - 1, 0, -1 do v = v * 256 + e:byte(at + i) end
        return v
    end
    return u(11, 2) == entries and u(17, 4) + u(13, 4) + 22 == size
end

local function compose(base, out, tmp, choices, index, dir)
    local fragments = index.fragments or {}
    local reader = Archiver.Reader:new()
    if not reader:open(base) then return nil, "cannot read " .. tostring(base) end

    -- The base is small (text only): keep it in memory. Images are never held more than one at a time.
    local files = {}
    for entry in reader:iterate() do
        if entry.mode == "file" then
            local data = entry.size == 0 and "" or reader:extractToMemory(entry.index)
            if not data then reader:close() return nil, "damaged Mass file: " .. entry.path end
            files[#files + 1] = { path = entry.path, data = data }
        end
    end
    local err = reader.err
    reader:close()
    if err or #files == 0 then return nil, "damaged Mass file: " .. tostring(err or base) end

    local images, added = {}, {}    -- ordered list of { name in zip, path on disk }
    local function usable(frag)
        if type(frag) ~= "table" or type(frag.images) ~= "table" or #frag.images == 0 then return false end
        for _, rel in ipairs(frag.images) do
            local f = io.open(dir .. "/" .. rel, "rb")
            if not f then return false end
            f:close()
        end
        return true
    end
    local seen, count = {}, 0
    for _, file in ipairs(files) do
        if file.path:match("%.x?html?$") and file.data:find("<!--chant:", 1, true) then
            local up = ""
            for _ in file.path:gmatch("/") do up = up .. "../" end
            file.data = file.data:gsub("<!%-%-chant:([%w_]+)%-%->", function(slot)
                seen[slot] = (seen[slot] or 0) + 1
                local id = choices[seen[slot] == 1 and slot or slot .. "#" .. seen[slot]]
                local frag = id and fragments[id]
                if not frag or not usable(frag) then return end
                local html = { '<div class="chant">' }
                if frag.title then html[2] = '<p class="chantname">' .. esc(frag.title) .. "</p>" end
                for _, rel in ipairs(frag.images) do
                    -- flat, unique name inside the EPUB
                    local name = "chantimg/" .. rel:gsub("^chant/", ""):gsub("[^%w%.]", "_")
                    if not added[name] then
                        added[name] = true
                        images[#images + 1] = { name = name, path = dir .. "/" .. rel }
                    end
                    html[#html + 1] = '<div class="staff"><img src="' .. up .. name .. '" alt=""/></div>'
                end
                html[#html + 1] = "</div>"
                count = count + 1
                return table.concat(html, "\n")
            end)
            file.data = file.data:gsub("</head>", function() return CSS .. "</head>" end, 1)
        end
    end
    if count == 0 then return nil, "no chant for this Mass" end

    for _, file in ipairs(files) do
        if file.path:match("%.opf$") then
            local up = ""
            for _ in file.path:gmatch("/") do up = up .. "../" end
            local items = {}
            for i, img in ipairs(images) do
                items[i] = ('<item id="chant%d" href="%s%s" media-type="image/png"/>'):format(i, up, img.name)
            end
            file.data = file.data:gsub("</manifest>", function() return table.concat(items) .. "</manifest>" end, 1)
        end
    end

    local writer = Archiver.Writer:new()
    if not writer:open(tmp, "epub") then return nil, "cannot write " .. tmp end
    local function add(name, data)
        if writer:addFileFromMemory(name, data) then return true end
        local e = writer.err
        writer:close()
        return nil, "cannot write " .. name .. ": " .. tostring(e)
    end
    -- mimetype has to be the first entry and stored; PNGs are compressed already.
    writer:setZipCompression("store")
    for _, file in ipairs(files) do
        if file.path == "mimetype" then
            local ok, e = add(file.path, file.data)
            if not ok then return nil, e end
        end
    end
    writer:setZipCompression("deflate")
    for _, file in ipairs(files) do
        if file.path ~= "mimetype" then
            local ok, e = add(file.path, file.data)
            if not ok then return nil, e end
        end
    end
    writer:setZipCompression("store")
    for _, img in ipairs(images) do
        local data = readFile(img.path)
        if not data or data:sub(1, 4) ~= "\137PNG" then
            writer:close()
            return nil, "damaged chant image " .. img.path
        end
        local ok, e = add(img.name, data)
        if not ok then return nil, e end
    end
    writer:close()
    if not zipComplete(tmp, #files + #images) then return nil, "incomplete file (is the storage full?)" end
    local ok, e = os.rename(tmp, out)
    if not ok then return nil, tostring(e) end
    return true
end

function chantmix.compose(base, out, choices, index, dir)
    if type(base) ~= "string" or type(out) ~= "string" or type(choices) ~= "table"
        or type(index) ~= "table" or type(dir) ~= "string" then
        return nil, "bad arguments"
    end
    local tmp = out .. ".tmp"
    local called, ok, err = pcall(compose, base, out, tmp, choices, index, dir)
    if called and ok then return true end
    os.remove(tmp)
    return nil, tostring(called and err or ok)
end

return chantmix
