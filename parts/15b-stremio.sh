#!/bin/bash
# parts/15b-stremio.sh — Stremio Enhanced (client) + Stremio Service (service de streaming)
#
# Client : Stremio Enhanced (github.com/REVENGE977/stremio-enhanced), client
# Electron qui charge web.stremio.com avec thèmes et plugins. Installé par le
# paquet AUR stremio-enhanced-bin, à la version de la dernière release amont :
# il dépaquette l'AppImage à la compilation (donc rien de FUSE au runtime),
# installe icônes + .desktop corrigés, s'appuie sur l'Electron système
# (electron45 + ffmpeg) et son launcher gère l'Ozone/Wayland via
# STREMIO_ENHANCED_OZONE_PLATFORM=x11|wayland|auto.
#
# Le correctif maison qui réécrivait package() de stremio-linux-shell-git pour
# copier un arbre vendor/cef a été supprimé : ce répertoire n'existe nulle part
# (aucun sous-module, aucune référence CEF dans le dépôt amont, qui construit
# désormais contre WebKitGTK 6.0) et le build mourait en package() sur
# « cp: cannot stat 'vendor/cef/*' ».
#
# Streaming : le client lance « flatpak run com.stremio.Service »
# (src/utils/StremioService.ts, branche linux) pour démarrer le service Stremio.
# Ce flatpak est donc une dépendance fonctionnelle, pas une option : sans lui le
# client s'ouvre mais ne lit rien.

echo ""
echo "🎬 Installation de Stremio Enhanced..."

# ─── Client ───────────────────────────────────────────────────────────────────
if pacman -Q stremio-enhanced-bin >/dev/null 2>&1 || pacman -Q stremio-enhanced >/dev/null 2>&1; then
  echo "  ✅ Client déjà installé : $(pacman -Q stremio-enhanced-bin 2>/dev/null || pacman -Q stremio-enhanced)"
else
  if command -v paru >/dev/null 2>&1; then
    paru -S --needed --noconfirm stremio-enhanced-bin || echo "  ⚠️  Échec de l'installation AUR (paru)."
  elif command -v yay >/dev/null 2>&1; then
    yay -S --needed --noconfirm stremio-enhanced-bin || echo "  ⚠️  Échec de l'installation AUR (yay)."
  else
    build_dir="${STREMIO_BUILD_DIR:-$HOME/.cache/dotfiles-build/stremio-enhanced-bin}"
    mkdir -p "$(dirname "$build_dir")"
    if [ -d "$build_dir/.git" ]; then
      git -C "$build_dir" pull --ff-only || true
    else
      git clone https://aur.archlinux.org/stremio-enhanced-bin.git "$build_dir"
    fi
    (cd "$build_dir" && makepkg -si --noconfirm) || echo "  ⚠️  Échec du build AUR (makepkg)."
  fi
fi

if command -v stremio-enhanced >/dev/null 2>&1; then
  echo "  ✅ Client en place : $(command -v stremio-enhanced)"
  echo "     (Native Wayland au besoin : STREMIO_ENHANCED_OZONE_PLATFORM=wayland)"
else
  echo "  ⚠️  Client Stremio Enhanced absent, le service sera installé quand même."
fi

# ─── Service de streaming (indispensable pour la lecture) ────────────────────
if command -v flatpak >/dev/null 2>&1; then
  if flatpak list --app --columns=application 2>/dev/null | grep -qx 'com.stremio.Service'; then
    echo "  ✅ Stremio Service déjà installé."
  else
    echo "  📥 Installation de Stremio Service (flatpak)..."
    flatpak install -y --noninteractive flathub com.stremio.Service \
      || echo "  ⚠️  Stremio Service non installé : le client ne pourra pas démarrer de flux."
  fi
else
  echo "  ⚠️  flatpak absent : installer com.stremio.Service, sinon pas de streaming."
fi
