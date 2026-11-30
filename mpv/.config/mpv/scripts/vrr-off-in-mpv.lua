local mp = require 'mp'

-- Désactive le VRR (Adaptive Sync) le temps d'une session mpv, puis le
-- restaure à la fermeture. Le LG C2 OLED "flicker" (pompage de luminosité)
-- quand le VRR fait varier le rafraîchissement — visible en plein écran, où
-- KWin engage l'adaptive sync. La vidéo est à framerate fixe : le VRR
-- n'apporte rien ici. On le coupe pour mpv seulement, les jeux gardent le VRR.
--
-- Sortie ciblée : voir `kscreen-doctor -o` si l'écran change de nom.

local OUTPUT = "HDMI-A-1"

local function set_vrr(policy)
    mp.command_native({
        name = "subprocess",
        playback_only = false,
        args = {"kscreen-doctor", "output." .. OUTPUT .. ".vrrpolicy." .. policy},
    })
end

set_vrr("never")
mp.register_event("shutdown", function() set_vrr("automatic") end)
