-- Test helper only: runs the Lua in $KO_REMOTE when that file appears (to send events that a mouse cannot).
local UIManager = require("ui/uimanager")
local W = require("ui/widget/container/widgetcontainer"):extend{ name = "remote" }
local path, running = os.getenv("KO_REMOTE"), false
local function poll()
    local f = path and io.open(path)
    if f then
        local code = f:read("*a") f:close() os.remove(path)
        local ok, err = pcall(assert(loadstring("local UIManager, Event = require('ui/uimanager'), require('ui/event')\n" .. code)))
        if not ok then require("logger").err("remote:", err) end
    end
    UIManager:scheduleIn(0.2, poll)
end
function W:init() if not running then running = true UIManager:scheduleIn(0.2, poll) end end
return W
