"""Catalogue partagé par bootstrap.sh et save.sh (Python standard)."""
import argparse
import base64
import configparser
import fcntl
import filecmp
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
USER_DIR = Path.home()
REPOSITORY = "rclone:OneDrive:Backup_PC/restic-repo"

# Les entrées terminées par / se limitent aux fichiers suivis par Git sous ce chemin.
PUBLIC = {
    "alacritty": ("alacritty", [".config/alacritty/alacritty.toml"]),
    "tmux": ("tmux", [".tmux.conf"]),
    "zsh": ("zsh", [".zshrc", ".p10k.zsh"]),
    "ghostty": ("ghostty", [".config/ghostty/config.ghostty"]),
    "git": ("git", [".gitconfig"]),
    "btop": ("btop", [".config/btop/btop.conf"]),
    "lsd": ("lsd", [".config/lsd/config.yaml", ".config/lsd/colors.yaml"]),
    "nvim": ("nvim", [".config/nvim/"]),
    "mpv": ("mpv", [".config/mpv/mpv.conf"]),
    "mpv-scripts": ("mpv", [".config/mpv/scripts/" + n for n in
                             ("ontop-on-play.lua", "autoresume.lua", "inhibit-idle.lua", "uosc/")]
                    + [".config/mpv/fonts/", ".config/mpv/script-opts/uosc.conf"]),
    "qwerty-fr": ("keyboard", [".config/kxkbrc"]),
    "zoom": ("local-apps", [f".local/share/applications/zoom-{n}.desktop" for n in ("in", "out", "reset")]),
    "mangohud": ("mangohud", [".config/MangoHud/custom.conf", ".config/MangoHud/MangoHud.conf"]),
    "onedrive": ("onedrive", [".config/systemd/user/rclone-onedrive.service"]),
}
PRIVATE = {
    "firefox": [".config/mozilla/firefox"],
    "thunderbird": [".thunderbird"],
    "calibre": [".config/calibre"],
    "sunshine": [".config/sunshine"],
    "lg-buddy": [".config/lg-buddy"],
    "known-hosts": [".ssh/known_hosts"],
    "clawier": [".config/clawier"],
    "rustdesk": [".config/rustdesk"],
    "lazygit": [".config/lazygit"],
    "dolphin": [".local/share/user-places.xbel"],
    "gtk-gruvbox": [".local/share/themes/Gruvbox-Dark"],
    "nas": [f"/etc/systemd/system/mnt-samba-{share}.{unit}" for share in ("data", "hdd")
            for unit in ("mount", "automount")],
}
# Le profil "nas" est extrait pour inspection, jamais installé dans /etc.
DESCRIPTIONS = {
    "qwerty-fr": "disposition de la session KDE (paquet xkb-qwerty-fr requis)",
    "alacritty": "terminal quotidien · session tmux main et Zsh",
    "ghostty": "ancien terminal, facultatif", "mpv-scripts": "uosc, reprise, premier plan et veille",
    "zoom": "boutons KDE, facteur de zoom et centrage", "onedrive": "service systemd utilisateur",
    "calibre": "préférences et extensions", "nas": "unités data/hdd · extraction uniquement",
    "gtk-gruvbox": "thème local GTK 3", "dolphin": "emplacements de la barre latérale",
    "ssh": "paire SSH GitHub", "rclone": "note Config Rclone",
}
PACKAGES = {
    "alacritty": "alacritty tmux zsh ttf-jetbrains-mono-nerd",
    "tmux": "tmux", "zsh": "zsh git fzf zoxide lsd", "ghostty": "ghostty",
    "git": "git", "btop": "btop", "lsd": "lsd", "nvim": "neovim git ripgrep tree-sitter-cli wl-clipboard lazygit",
    "mpv": "mpv", "mpv-scripts": "mpv", "mangohud": "mangohud",
    "onedrive": "rclone fuse3", "firefox": "firefox", "thunderbird": "thunderbird",
    "lazygit": "lazygit",
}
VAULT = {"ssh": "SSH GitHub", "rclone": "Config Rclone"}
CATALOG = {**dict.fromkeys(PUBLIC, "dépôt"), **dict.fromkeys(PRIVATE, "Restic"),
           **dict.fromkeys(VAULT, "Bitwarden")}


def run(*args, capture=False, **kwargs):
    result = subprocess.run(args, stdout=subprocess.PIPE if capture else None,
                            text=True, check=True, **kwargs)
    return result.stdout


def menu():
    for i, (name, backend) in enumerate(CATALOG.items(), 1):
        print(f"{i:2}  {name:13} {backend:10} {DESCRIPTIONS.get(name, '')}")


def choose(names):
    if not names:
        menu()
        if not sys.stdin.isatty():
            raise ValueError("Précise les composants en arguments, ou utilise --list.")
        names = input("Numéros ou noms séparés par des espaces (Entrée pour quitter) : ").replace(",", " ").split()
    result = []
    for name in names:
        if name.isdecimal() and 1 <= int(name) <= len(CATALOG):
            name = list(CATALOG)[int(name) - 1]
        if name not in CATALOG:
            raise ValueError(f"Composant inconnu : {name}")
        if name not in result:
            result.append(name)
    return result


def public_files(name):
    package, patterns = PUBLIC[name]
    base = ROOT / package
    for pattern in patterns:
        if pattern.endswith("/"):
            files = run("git", "-C", ROOT, "ls-files", "-z", "--", package + "/" + pattern, capture=True)
            if not files:
                raise ValueError(f"Aucun fichier suivi : {package}/{pattern}")
            for path in files.rstrip("\0").split("\0"):
                yield (ROOT / path).relative_to(base)
        else:
            yield Path(pattern)


def safe_parent(path, root):
    if path.parent.resolve() != root.resolve() / path.parent.relative_to(root):
        raise ValueError(f"Dossier parent redirigé : {path.parent}")


def install(entries, destination, replace, work):
    """Publie tout le composant ou remet ses fichiers précédents en cas d'erreur."""
    changes = []
    for source, rel in entries:
        target = destination / rel
        safe_parent(target, destination)
        if not source.exists() and not source.is_symlink():
            raise ValueError(f"Source absente : {source}")
        if not target.is_symlink() and source.is_file() and target.is_file() and filecmp.cmp(source, target, shallow=False):
            continue
        if not replace and os.path.lexists(target):
            raise ValueError(f"{target} existe déjà. Recommence avec --replace ou --extract DOSSIER.")
        changes.append((source, rel, target))
    completed = []
    try:
        for source, rel, target in changes:
            target.parent.mkdir(parents=True, exist_ok=True)
            previous = None
            if os.path.lexists(target):
                previous = work / "avant" / rel
                previous.parent.mkdir(parents=True, exist_ok=True)
                target.rename(previous)
                print(f"Copie précédente : {previous}", flush=True)
            completed.append((source, target, previous))
            source.rename(target)
    except BaseException:
        for source, target, previous in reversed(completed):
            if not os.path.lexists(source):
                target.rename(source)
            if previous is not None:
                previous.rename(target)
        raise


def zoom_config(save, output=None):
    if save:
        values = {key: run("kreadconfig6", "--file", "kwinrc", "--group", "Effect-zoom",
                           "--key", key, "--default", default, capture=True).strip()
                  for key, default in (("ZoomFactor", "1.2"), ("MouseTracking", "0"))}
    else:
        values = json.loads((ROOT / "zoom/settings.json").read_text())
    factor = float(values["ZoomFactor"])
    if not math.isfinite(factor) or factor <= 0 or values["MouseTracking"] not in ("0", "1", "2", "3"):
        raise ValueError("Réglages de zoom invalides.")
    if save or output is not None:
        output.write_text(json.dumps(values, indent=2) + "\n")
    else:
        for key in ("ZoomFactor", "MouseTracking"):
            run("kwriteconfig6", "--file", "kwinrc", "--group", "Effect-zoom", "--key", key, values[key])
        run("qdbus6", "org.kde.KWin", "/Effects", "org.kde.kwin.Effects.reconfigureEffect", "zoom")


def public_component(name, args, work, destination):
    save = args.mode == "save"
    package = ROOT / PUBLIC[name][0]
    entries = []
    for rel in public_files(name):
        source = (USER_DIR if save else package) / rel
        target_rel = Path(PUBLIC[name][0]) / rel if save else rel
        target = destination / target_rel
        if source.is_file() and target.is_file() and source.samefile(target):
            continue  # Anciens liens Stow.
        safe_parent(source, USER_DIR if save else package)
        if source.is_symlink() or not source.is_file():
            raise ValueError(f"Fichier absent ou lien inattendu : {source}")
        staged = work / "nouveau" / target_rel
        staged.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, staged)
        entries.append((staged, target_rel))
    if name == "zoom" and (save or args.extract):
        staged = work / "zoom.json"
        zoom_config(save, staged)
        entries.append((staged, Path("zoom/settings.json")))
    install(entries, destination, save or args.replace, work)
    if not save and not args.extract:
        if name == "zoom":
            zoom_config(False)
        elif name == "alacritty" and args.terminal_kde:
            for key, value in (("TerminalApplication", "alacritty"), ("TerminalService", "Alacritty.desktop")):
                run("kwriteconfig6", "--file", "kdeglobals", "--group", "General", "--key", key, value)
        elif name == "onedrive":
            run("systemctl", "--user", "daemon-reload")
            run("systemctl", "--user", "enable", "rclone-onedrive.service")


def private_component(name, args, work, destination):
    paths = [USER_DIR / p for p in PRIVATE[name]]
    if name in ("firefox", "calibre", "thunderbird") and (args.mode == "save" or
            (not args.extract and args.replace and any(p.exists() for p in paths))):
        if subprocess.run(["pgrep", "-u", str(os.getuid()), "-x", name], stdout=subprocess.DEVNULL).returncode == 0:
            raise ValueError(f"Ferme {name} avant de traiter son profil.")
    if args.mode == "save":
        for path in paths:
            if not path.exists() or path.is_symlink():
                raise ValueError(f"Source absente ou redirigée : {path}")
        run("restic", "backup", "--exclude-caches", "--tag", f"dotfiles:{name}", "--", *paths)
        return
    if name != "nas" and not args.replace and not args.extract:
        for path in paths:
            if path.is_dir():
                raise ValueError(f"{path} existe déjà. Choisis --extract DOSSIER ou --replace.")
    stage = work / "snapshot"
    # Partir du parent sauvegardé évite de restaurer les métadonnées de /home ou /etc.
    parent = paths[0].parent
    if any(path.parent != parent for path in paths):
        raise ValueError(f"Les chemins de {name} doivent partager leur dossier parent.")
    subtree = stage / parent.relative_to("/")
    subtree.mkdir(parents=True)
    cmd = ["restic", "restore", f"{args.snapshot}:{parent}", "--target", str(subtree), "--verify"]
    for path in paths:
        if args.snapshot == "latest":
            cmd.extend(["--path", str(path)])
        cmd.extend(["--include", "/" + path.name])
    run(*cmd)
    entries = []
    for path in paths:
        source = stage / path.relative_to("/")
        safe_parent(source, stage)
        if source.is_symlink() or not source.exists():
            raise ValueError(f"Chemin absent ou redirigé dans le snapshot : {path}")
        rel = path.relative_to("/") if name == "nas" else path.relative_to(USER_DIR)
        entries.append((source, rel))
    if name == "nas" and not args.extract:
        print(f"Unités à examiner dans {stage}/etc/systemd/system")
        return
    install(entries, destination, args.replace, work)
    if name == "gtk-gruvbox" and not args.extract:
        run("qdbus6", "org.kde.GtkConfig", "/GtkConfig", "org.kde.GtkConfig.setGtkTheme", "Gruvbox-Dark")


def bw_item(name):
    item_name = "Restic Password" if name == "restic-password" else VAULT[name]
    types = (1, 2) if name == "restic-password" else ((5,) if name == "ssh" else (2,))
    matches = [i for i in json.loads(run("bw", "list", "items", "--search", item_name, capture=True))
               if i["name"] == item_name and not i.get("deletedDate") and i["type"] in types]
    variable = "DOTFILES_BW_" + name.upper().replace("-", "_") + "_ID"
    wanted = os.environ.get(variable)
    if wanted:
        matches = [i for i in matches if i["id"] == wanted]
        if not matches:
            raise ValueError(f"{variable} ne correspond pas à {item_name}.")
    if len(matches) > 1:
        ids = ", ".join(i["id"] for i in matches)
        raise ValueError(f"Plusieurs entrées {item_name} : {ids}. Précise {variable}.")
    return matches[0] if matches else None


def vault_component(name, args, work, destination):
    item = bw_item(name)
    save = args.mode == "save"
    if not item and not save:
        raise ValueError(f"Entrée Bitwarden absente : {VAULT[name]}")
    if name == "rclone":
        rel = Path(".config/rclone/rclone.conf")
        data = (USER_DIR / rel).read_text() if save else item["notes"]
        parser = configparser.ConfigParser(interpolation=None)
        try:
            parser.read_string(data or "")
        except configparser.Error:
            raise ValueError("Format rclone invalide dans la configuration sélectionnée.") from None
        if not parser.has_section("OneDrive"):
            raise ValueError("Remote OneDrive absent de la configuration rclone.")
        fields = {"type": 2, "secureNote": {"type": 0}, "notes": data}
        files = [(rel, data)]
    else:
        priv, pub = Path(".ssh/id_ed25519"), Path(".ssh/id_ed25519.pub")
        keys = item.get("sshKey", {}) if item else {}
        private = (USER_DIR / priv).read_text() if save else keys["privateKey"]
        public = (USER_DIR / pub).read_text() if save else keys["publicKey"]
        probe = work / "cle"
        probe.write_text(private.rstrip() + "\n")
        try:
            derived = run("ssh-keygen", "-y", "-f", probe, capture=True).split()[:2]
        finally:
            probe.unlink()
        if derived != public.split()[:2] or derived[0] != "ssh-ed25519":
            raise ValueError("La paire SSH Ed25519 ne correspond pas.")
        if save and item:
            if derived != keys.get("publicKey", "").split()[:2] or private.strip() != keys.get("privateKey", "").strip():
                raise ValueError("Une autre clé SSH existe dans le coffre. Vérifie-la dans Bitwarden.")
            return
        fingerprint = run("ssh-keygen", "-lf", "-", input=public, capture=True).split()[1] if save else None
        fields = {"type": 5, "sshKey": {"privateKey": private, "publicKey": public, "keyFingerprint": fingerprint}}
        files = [(priv, private.rstrip() + "\n"), (pub, public.rstrip() + "\n")]
    if save:
        document = item or json.loads(run("bw", "get", "template", "item", capture=True))
        document.update(name=VAULT[name], **fields)
        encoded = base64.b64encode(json.dumps(document).encode()).decode()
        command = ["edit", "item", item["id"]] if item else ["create", "item"]
        run("bw", *command, input=encoded, capture=True)
    else:
        entries = []
        for rel, data in files:
            source = work / rel.name
            source.write_text(data)
            entries.append((source, rel))
        install(entries, destination, args.replace, work)


def main():
    mode = sys.argv[1]
    parser = argparse.ArgumentParser(prog="bash " + ("save.sh" if mode == "save" else "bootstrap.sh"),
                                     description="Choisir les composants à traiter. Entrée vide pour quitter.")
    parser.set_defaults(mode=mode, replace=False, extract=None, snapshot="latest", packages=False, terminal_kde=False)
    parser.add_argument("--list", action="store_true", help="afficher le catalogue")
    parser.add_argument("--bw-password", action="store_true", help="lire le mot de passe Restic dans Bitwarden")
    parser.add_argument("--dry-run", action="store_true", help="afficher le plan avant toute écriture")
    if mode == "restore":
        parser.add_argument("--windows-device", help="partition NTFS de Windows si la détection est ambiguë")
        parser.add_argument("--replace", action="store_true", help="mettre de côté les fichiers existants avant installation")
        parser.add_argument("--extract", type=Path, metavar="DOSSIER", help="extraire dans un nouveau dossier privé")
        parser.add_argument("--snapshot", default="latest", help="snapshot Restic à utiliser pour les profils")
        parser.add_argument("--terminal-kde", action="store_true", help="définir Alacritty comme terminal Plasma")
        parser.add_argument("--install", dest="packages", action="store_true", help="installer aussi les paquets Arch indiqués")
    parser.add_argument("components", nargs="*", metavar="COMPOSANT")
    args = parser.parse_args(sys.argv[2:])
    if mode == "restore":
        CATALOG["windows"] = "système"
    if args.list:
        menu()
        return
    selected = choose(args.components)
    if not selected:
        return
    if getattr(args, "windows_device", None) and "windows" not in selected:
        parser.error("--windows-device nécessite de sélectionner windows.")
    if "windows" in selected and args.extract:
        parser.error("Pour prévisualiser le montage Windows, utilise --dry-run.")
    if args.snapshot != "latest" and not any(n in PRIVATE for n in selected):
        parser.error("--snapshot attend un composant Restic.")
    if args.terminal_kde and "alacritty" not in selected:
        parser.error("--terminal-kde nécessite de sélectionner alacritty.")
    if args.extract and (args.replace or args.packages or args.terminal_kde):
        parser.error("--extract s'utilise seul avec la sélection et éventuellement --snapshot.")
    if args.extract:
        args.extract = args.extract.expanduser().absolute()
        if os.path.lexists(args.extract):
            parser.error("--extract attend le nom d'un nouveau dossier.")
    pkgs = []
    for name in selected:
        print(f"{name} · {CATALOG[name]}", flush=True)
        if name in PUBLIC:
            print("  " + ", ".join(PUBLIC[name][1]))
        elif name in PRIVATE:
            print("  " + ", ".join(PRIVATE[name]))
        elif name == "windows":
            windows = [sys.executable, "-I", ROOT / "lib/windows_mount.py"]
            if args.windows_device:
                windows.extend(["--device", args.windows_device])
            if args.dry_run:
                run(*windows, "--dry-run")
            else:
                print("  Montage NTFS à la demande · ajout au fstab avec sudo")
        else:
            print("  " + VAULT[name])
        if args.packages:
            pkgs += PACKAGES.get(name, "").split()
    if args.packages:
        if any(n in PRIVATE for n in selected):
            pkgs += ["restic"]
            if os.environ.get("RESTIC_REPOSITORY", REPOSITORY).startswith("rclone:"):
                pkgs += ["rclone"]
        pkgs = list(dict.fromkeys(pkgs))
        print("Paquets pacman :", " ".join(pkgs) or "aucun")
    if args.terminal_kde:
        print("Plasma · terminal par défaut : Alacritty")
    if args.dry_run:
        return
    if not args.components and input("Exécuter cette sélection ? [o/N] ").strip().lower() not in ("o", "oui"):
        return
    if pkgs:
        missing = subprocess.run(["pacman", "-T", "--", *pkgs], capture_output=True, text=True)
        if missing.returncode == 127 and missing.stdout.strip():
            run("sudo", "pacman", "-S", "--needed", "--", *missing.stdout.splitlines())
        else:
            missing.check_returncode()
    os.umask(0o077)
    if not os.environ.get("RESTIC_REPOSITORY_FILE"):
        os.environ.setdefault("RESTIC_REPOSITORY", REPOSITORY)
    if args.extract:
        args.extract.mkdir(mode=0o700, parents=True)
    save = mode == "save"
    # Verrou commun aux deux scripts, sans créer de fichier dans le dépôt.
    lock = os.open(USER_DIR, os.O_RDONLY | os.O_DIRECTORY)
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    opened_vault = False
    try:
        # Un choix rclone peut fournir le remote requis par les profils Restic.
        if not save and not args.extract and "rclone" in selected:
            selected.remove("rclone")
            selected.insert(0, "rclone")
        needs_restic = any(n in PRIVATE for n in selected)
        if any(n in VAULT for n in selected) or (args.bw_password and needs_restic):
            status = json.loads(run("bw", "status", capture=True))["status"]
            if status != "unlocked":
                action = "login" if status == "unauthenticated" else "unlock"
                os.environ["BW_SESSION"] = run("bw", action, "--raw", capture=True).strip()
                opened_vault = True
            run("bw", "sync", capture=True)
        if args.bw_password and needs_restic:
            entry = bw_item("restic-password")
            if not entry:
                raise ValueError("Entrée Restic Password absente du coffre.")
            password = entry.get("notes") or (entry.get("login") or {}).get("password")
            if not password or not password.strip():
                raise ValueError("Mot de passe Restic vide.")
            os.environ["RESTIC_PASSWORD"] = password.strip()
        for name in selected:
            if name == "windows":
                run(*windows)
                continue
            destination = args.extract or (ROOT if save and name in PUBLIC else USER_DIR)
            work = Path(tempfile.mkdtemp(prefix=".dotfiles-operation-", dir=destination.parent if destination == ROOT else destination))
            try:
                if name in PUBLIC:
                    public_component(name, args, work, destination)
                elif name in PRIVATE:
                    private_component(name, args, work, destination)
                else:
                    vault_component(name, args, work, destination)
            finally:
                # Ne conserver que les versions précédentes et les unités NAS demandées.
                for path in work.iterdir():
                    if path.name == "avant" or (name == "nas" and path.name == "snapshot" and not args.extract):
                        continue
                    if path.is_dir() and not path.is_symlink():
                        shutil.rmtree(path)
                    else:
                        path.unlink()
                if not any(work.iterdir()):
                    work.rmdir()
            print(f"{name} terminé.", flush=True)
    finally:
        if opened_vault:
            subprocess.run(["bw", "lock"], stdout=subprocess.DEVNULL)
        os.close(lock)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, OSError, subprocess.CalledProcessError, EOFError, configparser.Error) as exc:
        sys.exit(f"Interrompu : {exc}")
