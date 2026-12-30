-- Stands in for newmass.lua in UI tests: no network; "fetches" by copying a fixture after 1 s.
-- A file DIR/newmass/offline makes every fetch fail.
local lfs = require("libs/libkoreader-lfs")
local ffiUtil = require("ffi/util")
local M = {}
function M.list(dir, date)
    local rel = "newmass/" .. date .. "-1.epub"
    if lfs.attributes(dir .. "/" .. rel, "mode") == "file" then
        return { { label = "Test readings for " .. date, file = rel } }
    end
    return {}
end
function M.fetch(dir, date)
    ffiUtil.sleep(1)
    lfs.mkdir(dir .. "/newmass")
    if lfs.attributes(dir .. "/newmass/offline") then return nil, "No connection (stub)." end
    ffiUtil.copyFile(dir .. "/my-devotionals/My_own_book.epub", dir .. "/newmass/" .. date .. "-1.epub")
    return true
end
function M.fetchAhead() error("not used") end
function M.cleanup() end
return M
