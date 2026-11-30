local mp = require 'mp'

-- Empêche KDE d'éteindre l'écran pendant la lecture.
-- Nécessaire car gpu-context=x11vk fait tourner mpv sous XWayland :
-- le reset du screensaver X11 n'atteint pas le gestionnaire d'idle
-- Wayland de KDE. On tient donc un inhibiteur org.freedesktop.ScreenSaver
-- (même mécanisme que Firefox/VLC, respecté par PowerDevil) le temps
-- de la lecture, relâché en pause / fin / fermeture.

local cookie = nil

local function inhibit()
    if cookie then return end
    local r = mp.command_native({
        name = "subprocess",
        capture_stdout = true,
        playback_only = false,
        args = {"qdbus6", "org.freedesktop.ScreenSaver", "/ScreenSaver",
                "org.freedesktop.ScreenSaver.Inhibit", "mpv", "lecture vidéo"},
    })
    if r.status == 0 then
        local c = (r.stdout or ""):gsub("%s+", "")
        if c ~= "" then cookie = c end
    end
end

local function uninhibit()
    if not cookie then return end
    mp.command_native({
        name = "subprocess",
        playback_only = false,
        args = {"qdbus6", "org.freedesktop.ScreenSaver", "/ScreenSaver",
                "org.freedesktop.ScreenSaver.UnInhibit", cookie},
    })
    cookie = nil
end

local function update()
    local paused = mp.get_property_bool("pause")
    local idle = mp.get_property_bool("idle-active")
    if paused or idle then
        uninhibit()
    else
        inhibit()
    end
end

mp.observe_property("pause", "bool", update)
mp.observe_property("idle-active", "bool", update)
mp.register_event("end-file", uninhibit)
mp.register_event("shutdown", uninhibit)
