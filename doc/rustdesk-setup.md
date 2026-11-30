# RustDesk Server — Architecture & Setup

## Résumé

RustDesk Server OSS auto-hébergé via Docker, intégré au workflow de dotfiles.

## Architecture Réseau

```
[Client extérieur]
       │
       ▼
[VPN WireGuard — Freebox :5327/UDP]
       │
       ▼
[Ton PC — LAN (ex: 192.168.1.x)]
       │
       ▼
[Docker — RustDesk hbbs/hbbr]
       Ports : 21115-21117
```

**Règle d'or** : aucun port RustDesk n'est exposé sur Internet. L'accès passe uniquement par :
- Le **LAN local**
- Le **VPN WireGuard** de la Freebox (port `5327/UDP`)

## Ports Utilisés

| Port | Protocole | Service | Description |
|------|-----------|---------|-------------|
| 21115 | TCP | hbbs | Heartbeat |
| 21116 | TCP | hbbs | ID / Rendezvous |
| 21116 | UDP | hbbs | ID / Rendezvous (UDP) |
| 21117 | TCP | hbbr | Relay |

**Ne pas rediriger ces ports dans la Freebox.**

## Configuration Client RustDesk

Dans les paramètres du client RustDesk (résauau ID/Relay) :

- **ID Server** : IP de ton PC sur le LAN ou sur le VPN WireGuard
- **Relay Server** : même IP
- **Key** : contenu du fichier `~/.local/share/rustdesk-server/id_ed25519.pub`

## Fichiers

| Fichier | Rôle |
|---------|------|
| `docker/rustdesk/docker-compose.yml` | Stack Docker (hbbs + hbbr) |
| `system-services/rustdesk-server.service` | Template systemd |
| `parts/17-rustdesk.sh` | Script bootstrap |

## Données Persistantes

Les clés et la base de données sont stockées dans :

```
~/.local/share/rustdesk-server/
```

Ce répertoire est :
- **Sauvegardé** par Restic (via `save.sh`)
- **Exclu de Git** (données sensibles)

## Commandes Utiles

```bash
# État des conteneurs
docker compose -f ~/.dotfiles/docker/rustdesk/docker-compose.yml ps

# Logs
docker logs rustdesk-hbbs
docker logs rustdesk-hbbr

# Redémarrage
sudo systemctl restart rustdesk-server.service

# Arrêt
sudo systemctl stop rustdesk-server.service
```
