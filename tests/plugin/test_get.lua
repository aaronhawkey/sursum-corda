-- Run: tests/plugin/run_unit.sh. The parts of missalget.lua that need no screen.
local here = arg[0]:match("^(.*)/") or "."
package.path = here .. "/../../plugin/sursumcorda.koplugin/?.lua;" .. package.path
for __, m in ipairs{ "datastorage", "missaldata", "ui/network/manager", "missalui", "ui/uimanager", "libs/libkoreader-lfs", "logger", "util" } do
    package.loaded[m] = {}
end
package.loaded["ffi/util"] = { template = function(s) return s end }
package.loaded["gettext"] = function(s) return s end
local G = require("missalget")
for __, ok in ipairs{ "mass/2027-01/2027-01-01-1.epub", "index/mass.json", "chant/k08/1.png", "licences/texts.txt", "prayers/hail-mary.epub" } do
    assert(G.safeName(ok), ok)
end
for __, bad in ipairs{ "../x.epub", "mass/../../settings.json", "/etc/x.json", "plugins/x.epub", "mass/x.lua", "index/x.sh", "mass//x.epub", "mass\\x.epub",
    "newmass/x.epub", "my-devotionals/x.epub", "mass", "packs.json", "mass/a b.epub", ("mass/" .. ("a"):rep(300) .. ".epub") } do
    assert(not G.safeName(bad), bad)
end
assert(not G.safeName(nil))
local function manifest(change)
    local p = { id = "chant", label = "Chant", file = "missal-chant.zip", size = 10, files = 1, sha256 = ("a"):rep(64) }
    for k, v in pairs(change or {}) do p[k] = v end
    return G.checkManifest{ schema = 1, packs = { p } }
end
assert(manifest())
for __, c in ipairs{ { file = "../x.zip" }, { file = "a/b.zip" }, { file = "x.lua" }, { size = 0 }, { size = "1" }, { sha256 = "abc" }, { sha256 = ("Z"):rep(64) }, { id = "a/b" } } do
    assert(not manifest(c))
end
assert(not G.checkManifest(nil)) assert(not G.checkManifest{ schema = 2, packs = {} }) assert(not G.checkManifest{ schema = 1, packs = {} })
assert(G.newer("1.0.1", "1.0.0")) assert(G.newer("1.10", "1.9.9")) assert(not G.newer("1.0.0", "1.0.0")) assert(not G.newer(nil, "1.0.0"))
local meta = io.open(here .. "/../../plugin/sursumcorda.koplugin/_meta.lua"):read("*a")
assert(meta:find('version = "' .. G.VERSION .. '"', 1, true), "_meta.lua and missalget.lua agree on the version")
print("missalget: ok")
