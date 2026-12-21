import importlib.util
import json
import os
import subprocess
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1] / "install_kubuntu.py"
spec = importlib.util.spec_from_file_location("install_kubuntu", SCRIPT)
install = importlib.util.module_from_spec(spec)
spec.loader.exec_module(install)


class KubuntuTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.root = self.home / "Software/skwd-fresh"
        for mock in (patch.object(install, "HOME", self.home),
                     patch.object(install, "ROOT", self.root),
                     patch.dict(os.environ, {"HOME": str(self.home), "PATH": os.environ["PATH"]}, clear=True)):
            mock.start()
            self.addCleanup(mock.stop)

    def put(self, name, data="original"):
        path = self.home / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(data)
        return path

    def clone(self, name, url):
        self.put(name + "/.git/config", f'[remote "origin"]\n    url = {url}\n')
        return self.home / name

    def test_only_verified_old_clones_and_no_nested_moves(self):
        fork = "https://github.com/Arjunmkandhan/skwd-wall-custom.git"
        self.clone("Software/skwd-fresh", fork)
        old = self.clone("Software/skwd-custom/skwd-wall-custom", fork)
        upstream = self.clone("Software/skwd-wall", "git@github.com:liixini/skwd-wall.git")
        self.clone("Downloads/skwd-wall", "https://github.com/someone/skwd-wall.git")
        self.put("Software/skwd-wall/skwd-deck_old.deb")
        self.assertEqual(set(install.settings_and_files()[2]), {old, upstream})

    def test_backup_restore_and_reset_preserve_images(self):
        image = self.put("Pictures/Wallpapers/art/a.png")
        cached = self.put(".cache/skwd-wall-v2/online.jpg")
        folder = {"paths": {"wallpaper": "~/Pictures/Wallpapers"}}
        config = self.put(".config/skwd-wall-v2/config.json", json.dumps(dict(folder, other=True)))
        olddeb = self.put("Software/skwd-wall/skwd-deck_old.deb")
        other = self.put("Software/skwd-wall/unrelated.deb")
        settings, clean, files = install.settings_and_files()
        self.assertEqual(settings, config)
        self.assertEqual(clean, folder)
        backup = self.home / "backup"
        moved = []
        install.relocate(files, backup, moved)
        self.assertFalse(olddeb.exists())
        self.assertTrue((backup / cached.relative_to(self.home)).exists())
        self.assertTrue(other.exists())
        self.assertEqual(image.read_text(), "original")
        install.undo(moved)
        self.assertTrue(olddeb.exists() and cached.exists() and config.exists())
        install.relocate(files, backup, [])
        install.write_folders(settings, clean)
        self.assertEqual(json.loads(config.read_text()), folder)

    def test_configured_library_in_clone_blocks_switch(self):
        old = self.clone("Software/skwd-wall", "https://github.com/liixini/skwd-wall.git")
        self.put(".config/skwd-wall-v2/config.json",
                 json.dumps({"library": {"folders": [str(old / "images")]}}))
        with self.assertRaisesRegex(RuntimeError, "overlaps"):
            install.settings_and_files()

    def test_update_never_removes_packages_or_resets_state(self):
        install.validate_plan("Purg skwd-wall-v2 [1.0]")
        for plan, update in [("Purg skwd-wall-v2", True), ("Remv plasma-workspace", False)]:
            with self.assertRaises(RuntimeError):
                install.validate_plan(plan, update)
        with patch.object(install, "build", return_value="custom.deb"), \
                patch.object(install, "read", return_value="1"), \
                patch.object(install, "status", return_value=["not-installed", ""]), \
                patch.object(install, "support_package") as fetch:
            self.assertEqual(install.apt_plan(self.home, True), ["install", "custom.deb"])
            fetch.assert_not_called()

    def test_custom_daemon_override_is_per_user_and_reversible(self):
        config = self.put(".local/lib/skwd-wall-custom/skwd-walld.conf")
        script = SCRIPT.with_name("activate-daemon.sh")
        systemctl = self.put("bin/systemctl", '#!/bin/sh\necho "$@" >> "$HOME/calls"\n')
        systemctl.chmod(0o755)
        env = dict(os.environ, PATH=str(systemctl.parent) + os.pathsep + os.environ["PATH"])
        link = self.home / ".config/systemd/user/skwd-walld.service.d/90-skwd-wall-custom.conf"
        command = ["sh", str(script), str(config)]
        subprocess.run(command, env=env, check=True)
        self.assertEqual(link.readlink(), config)
        self.assertEqual((self.home / "calls").read_text().splitlines(),
                         ["--user daemon-reload", "--user try-restart skwd-walld.service"])
        link.unlink()
        systemctl.write_text("#!/bin/sh\nexit 1\n")
        self.assertNotEqual(subprocess.run(command, env=env, capture_output=True).returncode, 0)
        self.assertFalse(link.is_symlink())
        link.write_text("existing override")
        self.assertNotEqual(subprocess.run(command, env=env, capture_output=True).returncode, 0)
        self.assertEqual(link.read_text(), "existing override")

    def test_custom_package_contains_both_executables_and_service_config(self):
        binary = self.put("bin/skwd-wall", "picker")
        self.put("bin/skwd-walld", "daemon")
        with patch.object(install, "ROOT", SCRIPT.parents[1]), patch.object(install.sp, "run"):
            install.package(self.home, binary, "1")
        tree = self.home / "pkg/usr"
        for name in ("skwd-wall-custom", "skwd-walld-custom"):
            self.assertTrue(os.access(tree / "bin" / name, os.X_OK))
        service = (tree / "share/skwd-wall-custom/skwd-walld.conf").read_text()
        self.assertIn("ExecStart=/usr/bin/skwd-walld-custom --wait-for-session", service)

    def test_invalid_download_rejected(self):
        with patch.object(install.sp, "run"):
            (self.home / "skwd-deck_1.0.0.beta.29-1_amd64.deb").write_bytes(b"invalid")
            with self.assertRaisesRegex(RuntimeError, "Checksum"):
                install.support_package(self.home, "skwd-deck")


if __name__ == "__main__":
    unittest.main()
