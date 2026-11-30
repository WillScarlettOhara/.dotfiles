#!/bin/bash
# parts/13-restic-restore.sh — Restore user profiles and system configs via Restic

echo ""
echo "🔄 Restauration via Restic..."
export RESTIC_REPOSITORY="rclone:OneDrive:Backup_PC/restic-repo"

if ! restic snapshots &>/dev/null; then
  echo "  ⚠️  Aucun snapshot Restic trouvé. Première installation."
  return 0
fi

# ⚠️ save.sh crée DEUX snapshots par exécution : un pour les profils, un pour le système,
# sauvé environ deux minutes plus tard. `latest` désigne donc toujours le snapshot système,
# qui ne contient aucun chemin de profil : sans ancrage, la restauration des profils
# ci-dessous ne ramenait strictement rien, silencieusement. `--path` force `latest` à ne
# considérer que les snapshots contenant le chemin donné (restic >= 0.17).
RESTIC_LOG="/tmp/restic-restore-$(date +%Y%m%d_%H%M%S).log"

if command -v jq >/dev/null 2>&1; then
  profile_snap=$(restic snapshots --json --latest 1 --path "$HOME/.config/mozilla/firefox" 2>/dev/null \
    | jq -r '.[0].short_id // "aucun"')
  system_snap=$(restic snapshots --json --latest 1 --path /etc/fstab 2>/dev/null \
    | jq -r '.[0].short_id // "aucun"')
  echo "     snapshots ciblés — profils : $profile_snap · système : $system_snap"
fi

echo "  ⏳ Restauration des profils utilisateurs..."
# Restic replace nativement les fichiers aux bons endroits grâce aux chemins absolus.
# On pointe directement sur / comme cible (sans danger car il ne restaure QUE les --include)
if ! restic restore -v latest --target / \
  --path "$HOME/.config/mozilla/firefox" \
  --include "$HOME/.config/opencode" \
  --include "$HOME/.local/share/opencode/auth.json" \
  --include "$HOME/.config/sunshine" \
  --include "$HOME/.config/mozilla/firefox" \
  --include "$HOME/.thunderbird" \
  --include "$HOME/.config/libreoffice" \
  --include "$HOME/.config/calibre" \
  --include "$HOME/.config/lg-buddy" \
  --include "$HOME/.local/share/sigil-ebook" \
  --include "$HOME/.ssh/known_hosts" \
  >"$RESTIC_LOG" 2>&1; then
  echo "  ⚠️  Restauration des profils en échec — détails dans $RESTIC_LOG"
  tail -n 5 "$RESTIC_LOG" | sed 's/^/      /'
else
  echo "  ✅ Profils restaurés ($(grep -c '^restoring ' "$RESTIC_LOG" 2>/dev/null || echo '?') entrées)."
fi

echo "  ⏳ Restauration des configs système chiffrées (IPs, VM, fstab)..."
# rclone config lives in user home — tell sudo-spawned rclone where to find it
export RCLONE_CONFIG="${RCLONE_CONFIG:-$HOME/.config/rclone/rclone.conf}"
if ! sudo --preserve-env=RESTIC_REPOSITORY,RESTIC_PASSWORD,RCLONE_CONFIG restic restore -v latest --target / \
  --path /etc/fstab \
  --include "/var/lib/bluetooth" \
  --include "/etc/samba" \
  --include "/etc/fstab" \
  --include "/etc/systemd/system/mnt-calibreweb.mount" \
  --include "/etc/systemd/system/mnt-torrent.mount" \
  --include "/vmstore/win11.qcow2" \
  --include "$HOME/VMs/win11.xml" \
  --include "$HOME/VMs/win11_VARS.fd" \
  >>"$RESTIC_LOG" 2>&1; then
  echo "  ⚠️  Restauration système en échec — détails dans $RESTIC_LOG"
  tail -n 5 "$RESTIC_LOG" | sed 's/^/      /'
else
  echo "  ✅ Configs système restaurées ($(grep -c '^restoring ' "$RESTIC_LOG" 2>/dev/null || echo '?') entrées au total)."
fi

sudo chmod 600 /etc/samba/.credentials 2>/dev/null || true

if [ ! -f /etc/samba/smb.conf ]; then
  sudo tee /etc/samba/smb.conf >/dev/null <<SMBEOF
[global]
   workgroup = WORKGROUP
   client min protocol = SMB2
SMBEOF
fi

if grep -q 'x-systemd.automount' /etc/fstab 2>/dev/null; then
  sudo systemctl restart mnt-samba-data.automount 2>/dev/null || true
fi

sudo systemctl daemon-reload 2>/dev/null || true
sudo systemctl restart bluetooth 2>/dev/null || true
