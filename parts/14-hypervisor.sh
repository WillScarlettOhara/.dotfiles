#!/bin/bash
# parts/14-hypervisor.sh — Prepare hypervisor, mount points, and VMs

echo ""
echo "🖥️  Préparation de l'hyperviseur et des mounts..."

sudo mkdir -p /mnt/calibreweb /mnt/torrent /mnt/2TB /mnt/samba/data
sudo chown "$USER:$USER" /mnt/calibreweb /mnt/torrent
sudo mkdir -p /etc/samba

# Disque VM hors de /home (déplacé pour libérer de la place sur /home)
sudo mkdir -p /vmstore
sudo chown "$USER:$USER" /vmstore
[ -f /vmstore/win11.qcow2 ] && sudo chown "$USER:$USER" /vmstore/win11.qcow2 || true

VIRTIO_ISO="$HOME/VMs/virtio-win.iso"
VIRTIO_URL="https://fedorapeople.org/groups/virt/virtio-win/direct-downloads/stable-virtio/virtio-win.iso"
# fedorapeople bride souvent les connexions (~80 Kio/s mesurés) et l'ISO dépasse 800 Mio :
# un wget -q sans reprise ni timeout bloquait toutes les parties suivantes sans rien afficher,
# et un ISO partiel faisait ensuite croire à la partie 14 qu'il était déjà en place.
# wget -c complète un fichier partiel et ne fait rien si l'ISO est déjà entier.
mkdir -p "$HOME/VMs"
if ! (cd "$HOME/VMs" && wget -c --timeout=30 --tries=3 --progress=dot:mega "$VIRTIO_URL"); then
  echo "  ⚠️  virtio-win.iso incomplet (téléchargement interrompu)."
  echo "     À reprendre plus tard : cd ~/VMs && wget -c $VIRTIO_URL"
  echo "     L'ISO ne sert qu'aux pilotes du guest Windows : les parties suivantes continuent."
else
  chmod 644 "$VIRTIO_ISO"
fi

sudo systemctl daemon-reload
for mnt in mnt-calibreweb.mount mnt-torrent.mount; do
  if [ -f "/etc/systemd/system/$mnt" ]; then
    sudo systemctl enable --now "$mnt" 2>/dev/null || true
  fi
done

sudo systemctl enable --now libvirtd
sudo usermod -aG libvirt,kvm "$USER"
if [ -f "$HOME/VMs/win11.xml" ]; then
  virsh -c qemu:///session define "$HOME/VMs/win11.xml" 2>/dev/null || true
fi

if [ -f /etc/fstab ] && grep -q "ntfs3\|cifs" /etc/fstab 2>/dev/null; then
  sudo mount -a 2>/dev/null || true
fi