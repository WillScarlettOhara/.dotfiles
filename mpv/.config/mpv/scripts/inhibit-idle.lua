local mp = require("mp")

local file_loaded = false
local request

local function release()
    if request then
        mp.abort_async_command(request)
        request = nil
    end
end

local function update()
    if not file_loaded or mp.get_property_bool("pause", true) then
        release()
    elseif not request then
        -- La connexion à KDE doit rester ouverte pendant toute la lecture.
        local id
        id = mp.command_native_async({
            name = "subprocess",
            args = {"kde-inhibit", "--screenSaver", "sleep", "infinity"},
            playback_only = true,
        }, function(success, result, err)
            if request == id then
                request = nil
                if not success or result.status ~= 0 then
                    mp.msg.warn("Inhibition de veille interrompue : " .. tostring(err or (result and result.status)))
                end
            end
        end)
        request = id
    end
end

mp.register_event("file-loaded", function()
    file_loaded = true
    update()
end)
mp.observe_property("pause", "bool", update)
mp.register_event("end-file", function()
    file_loaded = false
    release()
end)
mp.register_event("shutdown", release)
