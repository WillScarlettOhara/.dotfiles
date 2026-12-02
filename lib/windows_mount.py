"""Configurer uniquement le volume NTFS choisi, en conservant le fstab de l'installation."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import pwd
import re
import shutil
import subprocess
import sys
import tempfile


def inventory():
    data = subprocess.check_output(["lsblk", "--json", "--list", "--paths", "--output",
                                    "PATH,TYPE,FSTYPE,UUID,SIZE,MOUNTPOINTS"], text=True)
    return json.loads(data)["blockdevices"]


def choose(devices, requested):
    candidates = [d for d in devices if d["type"] == "part" and d["fstype"] == "ntfs"]
    if requested:
        path = str(Path(requested).resolve())
        matches = [d for d in candidates if d["path"] == path]
    else:
        matches = [d for d in candidates if any(
            mount and (Path(mount) / "Windows/System32/config/SYSTEM").is_file()
            and (Path(mount) / "Users").is_dir() for mount in d["mountpoints"])]
    if len(matches) != 1:
        choices = ", ".join(f"{d['path']} ({d['size']})" for d in candidates)
        raise ValueError(f"Sélection Windows indéterminée. Partitions NTFS : {choices or 'aucune'}. "
                         "Utilise --windows-device /dev/… pour désigner la partition Windows.")
    device = matches[0]
    uuid = device["uuid"] or ""
    if not re.fullmatch(r"[a-fA-F0-9]{16}", uuid) or sum(
            (d["uuid"] or "").lower() == uuid.lower() for d in devices) != 1:
        raise ValueError("UUID NTFS absent, invalide ou dupliqué.")
    return device


def entry(device, user):
    if not re.fullmatch(r"[a-zA-Z0-9_.-]+", user.pw_name) or user.pw_name in (".", ".."):
        raise ValueError("Nom utilisateur incompatible avec le chemin de montage.")
    target = Path("/run/media") / user.pw_name / device["uuid"]
    options = (f"nosuid,nodev,uid={user.pw_uid},gid={user.pw_gid},umask=0077,windows_names,"
               "nofail,x-systemd.automount,x-systemd.device-timeout=5s,x-gvfs-show")
    return target, f"UUID={device['uuid']} {target} ntfs3 {options} 0 0"


def needs_entry(fstab, device, target, line):
    # libmount résout également les alias LABEL, PARTUUID et /dev/disk/by-*.
    result = subprocess.run(["findmnt", "--fstab", "--tab-file", fstab, "--evaluate", "--source",
                             device["path"], "--noheadings", "--output", "TARGET"], capture_output=True, text=True)
    if result.returncode not in (0, 1) or result.stderr.strip():
        raise ValueError("Impossible de vérifier les entrées existantes du fstab.")
    expected = line.split()
    same = False
    for raw in fstab.read_text().splitlines():
        fields = raw.split("#", 1)[0].split()
        if len(fields) < 2:
            continue
        if fields == expected and not same:
            same = True
        elif fields[0].lower() == expected[0].lower() or fields[1] == str(target):
            raise ValueError("Une autre entrée utilise déjà cet UUID ou ce chemin dans fstab.")
    if result.stdout.splitlines() != ([str(target)] if same else []):
        raise ValueError("Une autre entrée fstab désigne déjà cette partition.")
    return not same


def apply(fstab, device, target, line):
    # Le verrou du dossier reste valide même après le remplacement atomique de fstab.
    lock = os.open(fstab.parent, os.O_DIRECTORY)
    try:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if fstab.is_symlink() or not fstab.is_file():
            raise ValueError("fstab doit être un fichier ordinaire.")
        if not needs_entry(fstab, device, target, line):
            return
        old = fstab.read_bytes()
        if os.path.realpath(target) != str(target):
            raise ValueError("Le point de montage contient un lien symbolique.")
        if target.exists() and str(target) not in device["mountpoints"] and (
                os.path.ismount(target) or any(target.iterdir())):
            raise ValueError(f"Le dossier {target} est déjà occupé.")
        target.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=fstab.parent, prefix=".fstab-windows-", delete=False) as temp:
            candidate = Path(temp.name)
        try:
            shutil.copy2(fstab, candidate)
            with candidate.open("ab") as out:
                if old and not old.endswith(b"\n"):
                    out.write(b"\n")
                out.write((line + "\n").encode())
                out.flush()
                os.fsync(out.fileno())
            subprocess.run(["findmnt", "--verify", "--tab-file", candidate], check=True)
            with tempfile.NamedTemporaryFile(dir=fstab.parent, prefix="fstab.avant-windows-", delete=False) as backup:
                backup.write(old)
                backup.flush()
                os.fsync(backup.fileno())
            if old != fstab.read_bytes():
                raise ValueError("fstab a changé pendant la vérification. Relance le script.")
            os.replace(candidate, fstab)
            os.fsync(lock)
            print(f"Version précédente : {backup.name}", flush=True)
        finally:
            candidate.unlink(missing_ok=True)
    finally:
        os.close(lock)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--device")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--apply-uuid", help=argparse.SUPPRESS)
    args = parser.parse_args()
    device = choose(inventory(), args.device)
    privileged = args.apply_uuid is not None
    if privileged:
        if os.getuid() != 0 or device["uuid"] != args.apply_uuid or not os.environ.get("SUDO_UID"):
            raise ValueError("La partition ou l'identité de l'utilisateur a changé.")
        user = pwd.getpwuid(int(os.environ["SUDO_UID"]))
    else:
        user = pwd.getpwuid(os.getuid())
        if user.pw_uid == 0:
            raise ValueError("Lance le bootstrap depuis le compte utilisateur.")
    target, line = entry(device, user)
    fstab = Path("/etc/fstab")
    if privileged:
        apply(fstab, device, target, line)
        subprocess.run(["systemctl", "daemon-reload"], check=True)
        print(f"Montage automatique au prochain démarrage : {target}")
        return
    needed = needs_entry(fstab, device, target, line)
    print(f"{device['path']} ({device['size']})\n{line}", flush=True)
    if not needed:
        print("Entrée déjà configurée.")
    if not args.dry_run and needed:
        subprocess.run(["sudo", sys.executable, "-I", __file__, "--device", device["path"],
                        "--apply-uuid", device["uuid"]], check=True)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        sys.exit(f"Montage Windows : {exc}")
