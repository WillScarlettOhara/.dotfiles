from pathlib import Path
import tempfile
import unittest

from lib import windows_mount as windows


class WindowsMountTest(unittest.TestCase):
    def test_require_selection_and_reject_duplicate_uuid(self):
        disk = {"path": "/dev/example1", "type": "part", "fstype": "ntfs",
                "uuid": "FEDCBA9876543210", "mountpoints": [], "size": "30G"}
        with self.assertRaisesRegex(ValueError, "indéterminée"):
            windows.choose([disk], None)
        self.assertEqual(windows.choose([disk], disk["path"]), disk)
        with self.assertRaisesRegex(ValueError, "dupliqué"):
            windows.choose([disk, dict(disk, path="/dev/example2")], disk["path"])

    def test_conflicting_target_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            fstab = Path(folder) / "fstab"
            fstab.write_text("tmpfs /mnt/windows tmpfs defaults 0 0\n")
            disk = {"path": "/dev/example1", "uuid": "FEDCBA9876543210"}
            with self.assertRaisesRegex(ValueError, "autre entrée"):
                windows.needs_entry(fstab, disk, Path("/mnt/windows"),
                                    "UUID=FEDCBA9876543210 /mnt/windows ntfs3 nofail 0 0")
