#!/usr/bin/env bash
# 15d — Correctifs Bluetooth pour la carte combo AzureWave RTL8852CE/CU.
#
# Le WiFi (rtw89_8852ce) et le Bluetooth (btusb/btrtl, RTL8852CU) partagent la même
# puce : l'ASPM L1/L1ss du WiFi fige le contrôleur BT et la souris Razer Basilisk X
# HyperSpeed se déconnecte (voir doc/bluetooth-rtl8852-fix.md). Ces deux fichiers
# étaient tracés dans le repo mais aucune partie du bootstrap ne les installait, et
# le /etc/modprobe.d/btusb.conf « préexistant » n'existe que sur les machines déjà
# bricolées. Résultat vérifié après un reprovisioning : disable_aspm_l1=N,
# disable_aspm_l1ss=N, btusb enable_autosuspend=Y, aucun des trois fichiers sous /etc.

DOTFILES_DIR="${DOTFILES_DIR:-$HOME/.dotfiles}"
SYS="$DOTFILES_DIR/system/etc"

if [ ! -d "$SYS" ]; then
  echo "  ⚠️  $SYS introuvable : correctifs RTL8852 non appliqués." >&2
  return 0
fi

echo "  Déploiement des correctifs RTL8852 (WiFi/BT partagés)..."
sudo mkdir -p /etc/modprobe.d /etc/udev/rules.d

if [ -f "$SYS/modprobe.d/rtw89.conf" ]; then
  sudo install -m 644 "$SYS/modprobe.d/rtw89.conf" /etc/modprobe.d/rtw89.conf
  echo "    ✅ /etc/modprobe.d/rtw89.conf (ASPM L1/L1ss + ps_mode rtw89 désactivés)"
fi

if [ -f "$SYS/udev/rules.d/81-bluetooth-rtl8852.rules" ]; then
  sudo install -m 644 "$SYS/udev/rules.d/81-bluetooth-rtl8852.rules" /etc/udev/rules.d/81-bluetooth-rtl8852.rules
  echo "    ✅ /etc/udev/rules.d/81-bluetooth-rtl8852.rules (radio BT maintenue sous tension)"
fi

if ! grep -qs 'enable_autosuspend' /etc/modprobe.d/btusb.conf 2>/dev/null; then
  echo 'options btusb enable_autosuspend=0' | sudo tee /etc/modprobe.d/btusb.conf >/dev/null
  echo "    ✅ /etc/modprobe.d/btusb.conf (autosuspend du contrôleur BT désactivé)"
fi

sudo udevadm control --reload-rules

# La radio est déjà énumérée : on la sort d'autosuspend tout de suite, sinon il
# faudrait un rebranchement/reboot pour que la règle udev s'applique.
for d in /sys/bus/usb/devices/*/; do
  if [ -f "$d/idVendor" ] && [ -f "$d/idProduct" ] \
     && grep -q '13d3' "$d/idVendor" 2>/dev/null \
     && grep -q '3586' "$d/idProduct" 2>/dev/null; then
    if [ -e "$d/power/control" ]; then
      printf 'on\n' | sudo tee "$d/power/control" >/dev/null 2>&1 || true
      echo "    ✅ radio BT ($(basename "$d")) sortie d'autosuspend"
    fi
  fi
done

# rtw89 est chargé et en usage : décharger/recharger le module est hasardeux,
# seules les options modprobe prises au boot sont fiables.
if [ "$(cat /sys/module/rtw89_pci/parameters/disable_aspm_l1ss 2>/dev/null)" != "Y" ]; then
  echo "  ⚠️  options rtw89/btusb non effectives dans ce boot : redémarrer pour les appliquer."
fi
