#!/bin/bash
# parts/17-rustdesk.sh — RustDesk Server Docker

echo ""
echo "🖥️  Configuration de RustDesk Server..."

RUSTDESK_DATA="$HOME/.local/share/rustdesk-server"
mkdir -p "$RUSTDESK_DATA"

# --- Ensure Docker is running ---
if ! systemctl is-active --quiet docker.service; then
  echo "  🐳 Démarrage de Docker..."
  sudo systemctl enable --now docker.service
fi

# --- Ensure user is in docker group ---
if ! groups "$USER" | grep -qw docker; then
  echo "  👤 Ajout de $USER au groupe docker..."
  sudo usermod -aG docker "$USER"
  echo "    ℹ️  Effectif à la prochaine session (le groupe ne change pas le shell courant)."
fi

# Le socket se teste, il ne se déduit pas de la base : « groups $USER » lit la
# base déjà modifiée par usermod, alors que les credentials du shell courant ne
# portent pas encore le groupe docker — d'où « permission denied while trying to
# connect to the docker API at unix:///var/run/docker.sock ».
docker_ok() { timeout 10 docker info >/dev/null 2>&1; }

# --- Install systemd service ---
echo "  📄 Installation du service systemd..."
sudo tee /etc/systemd/system/rustdesk-server.service >/dev/null <<EOF
[Unit]
Description=RustDesk Server (hbbs + hbbr)
After=docker.service network-online.target
Wants=network-online.target

[Service]
Type=oneshot
RemainAfterExit=yes
WorkingDirectory=$HOME/.dotfiles/docker/rustdesk
ExecStart=/usr/bin/docker compose up -d
ExecStop=/usr/bin/docker compose down
ExecReload=/usr/bin/docker compose up -d

[Install]
WantedBy=multi-user.target
EOF

sudo systemctl daemon-reload
sudo systemctl enable --now rustdesk-server.service

# --- Pull and start containers ---
# C'est l'unité systemd (exécutée par root, donc en accès au socket) qui fait le
# pull et démarre les conteneurs : on la relance au lieu de rejouer « docker
# compose » du côté utilisateur, ce qui échouait tant que le groupe docker
# n'était pas actif dans la session courante.
echo "  🚀 Démarrage des conteneurs via rustdesk-server.service..."
sudo systemctl restart rustdesk-server.service

# Wait for key generation
echo "  ⏳ Attente de la génération des clés..."
for _ in {1..30}; do
  if [ -f "$RUSTDESK_DATA/id_ed25519.pub" ]; then
    break
  fi
  sleep 2
done

if docker_ok; then
  echo "  📦 Conteneurs :"
  docker ps --filter name=rustdesk --format '    {{.Names}}  {{.Status}}'
fi

# --- Firewall ---
echo "  🔥 Configuration du pare-feu..."
if command -v firewall-cmd &>/dev/null; then
  sudo firewall-cmd --permanent --add-port=21115/tcp
  sudo firewall-cmd --permanent --add-port=21116/tcp
  sudo firewall-cmd --permanent --add-port=21116/udp
  sudo firewall-cmd --permanent --add-port=21117/tcp
  sudo firewall-cmd --reload
  echo "    ✅ Ports ouverts via firewall-cmd."
elif command -v ufw &>/dev/null; then
  sudo ufw allow 21115/tcp
  sudo ufw allow 21116/tcp
  sudo ufw allow 21116/udp
  sudo ufw allow 21117/tcp
  echo "    ✅ Ports ouverts via ufw."
else
  echo "    ⚠️  Aucun pare-feu détecté (firewall-cmd/ufw)."
fi

echo ""
echo "✅ RustDesk Server configuré."
echo ""
echo "════════════════════════════════════════════════════════════"
echo "📋 INFORMATIONS DE CONNEXION"
echo "════════════════════════════════════════════════════════════"
echo ""
if [ -f "$RUSTDESK_DATA/id_ed25519.pub" ]; then
  echo "🔑 Clé publique du serveur :"
  cat "$RUSTDESK_DATA/id_ed25519.pub"
  echo "   (paire créée le $(stat -c %y "$RUSTDESK_DATA/id_ed25519.pub" 2>/dev/null | cut -d. -f1))"
  echo "   ℹ️  Une installation fraîche génère une NOUVELLE clé : les clients déjà"
  echo "      configurés avec l'ancienne clé sont rejetés. Soit ressaisir cette clé"
  echo "      dans chaque client, soit restaurer l'ancienne paire id_ed25519 depuis"
  echo "      les sauvegardes restic puis « systemctl restart rustdesk-server.service »."
else
  echo "⚠️  Clé non encore générée. Vérifiez les logs :"
  echo "   docker logs rustdesk-hbbs"
fi
echo ""
echo "⚠️  NE REDIRIGEZ PAS ces ports sur Internet (Freebox) :"
echo "   21115/tcp, 21116/tcp+udp, 21117/tcp"
echo ""
echo "   Accès autorisé uniquement via :"
echo "   • Réseau local (LAN)"
echo "   • VPN WireGuard Freebox (port 5327)"
echo ""
echo "   Dans le client RustDesk, configurez :"
echo "   • ID Server   : <IP locale ou IP VPN du PC>"
echo "   • Relay Server: <IP locale ou IP VPN du PC>"
echo "   • Key         : (voir clé publique ci-dessus)"
echo "════════════════════════════════════════════════════════════"
