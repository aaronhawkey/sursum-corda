-- Run by test_newmass.py with KOReader's luajit, from KOReader's folder.
-- args: module path, base url, missal dir, today, then a Lua chunk that prints JSON via out(...)
local module, base, dir, today, chunk = ...
require("setupkoenv")
local json = require("json")
function out(...) io.write("@@", json.encode({ n = select("#", ...), ... }), "\n") end
NM = dofile(module)
NM.base_url, NM.pause, NM.block_timeout, NM.total_timeout = base, 0, 1, 3
NM.today = function() return today end
DIR = dir
assert(loadstring(chunk))()
