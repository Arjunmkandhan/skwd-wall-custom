#!/usr/bin/env python3
"""Clean Skwd picker switch for Kubuntu amd64. Run as your normal Plasma user."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess as sp
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
HOME = Path.home().resolve()
UNIT = "skwd-walld.service"
CUSTOM = "skwd-wall-custom"
ORIGINAL = "skwd-wall-v2"
VERSION = "1.0.0~beta.29-1"
SERVICE = ["systemctl", "--user"]
CORE = ["skwd-paper", "skwd-deck", "skwd-paper-plasma"]
RELEASE = "https://github.com/liixini/skwd-wall/releases/download/v1.0.0-beta.29"
HASHES = {
    "skwd-deck": "327838c321cb36311fb0f4ac86b02bad89d29f128bcb6da0cecf0c9012937eb9",
    "skwd-lens": "269e0765c9cf99b7b21c7dae755fce781a16c6f19800fcddcf8a6487b842c652",
    "skwd-paper-plasma": "52b03aa53268d6b7957dcd170205f9d5bfcc7af400ef23e8c679cd2bbfe871cf",
    "skwd-paper": "50b07a0596841b8b6f0811f6f94251811807111cc0bf0ff4befcdeceec9b8b4c",
}
BINARIES = [CUSTOM, "skwd-walld-custom", ORIGINAL, "skwd-walld", "skwd-paper-v2", "skwd-wall-still",
            "skwd-wall-vk", "skwd-helm", "skwd-wall-scan", "skwd-wall-draw",
            "skwd-wall-effects", "skwd-lens"]
APT = ["/usr/bin/apt-get", "--no-install-recommends", "--reinstall", "--purge"]
ENV = dict(os.environ, LC_ALL="C")


def require(ok, reason):
    if not ok:
        raise RuntimeError(reason)


def read(cmd):
    return sp.check_output(cmd, env=ENV, text=True).strip()


def status(name):
    proc = sp.run(["dpkg-query", "-W", "-f=${db:Status-Status} ${Version}", name],
                  capture_output=True, env=ENV, text=True)
    return proc.stdout.split() if proc.returncode == 0 else ["not-installed", ""]


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def support_package(work, name):
    filename = f"{name}_1.0.0.beta.29-1_amd64.deb"
    path = work / filename
    existing = HOME / "Software/skwd-wall" / filename
    if existing.is_file() and not existing.is_symlink() and digest(existing) == HASHES[name]:
        shutil.copyfile(existing, path)
    else:
        sp.run(["curl", "--fail", "--location", "--proto", "=https", "--retry", "2",
                "--output", str(path), f"{RELEASE}/{filename}"], check=True)
    require(digest(path) == HASHES[name], f"Checksum mismatch for {name}")
    return path


def build(work):
    # Build a clean snapshot. The three pinned sibling checkouts live only in work.
    src = work / CUSTOM
    revision = read(["git", "-C", str(ROOT), "rev-parse", "HEAD"])
    sp.run(["git", "clone", "--quiet", "--local", "--no-hardlinks", str(ROOT), str(src)], check=True)
    require(read(["git", "-C", str(src), "rev-parse", "HEAD"]) == revision, "Checkout changed")
    env = dict(os.environ, CARGO_TARGET_DIR=str(work / "target"),
               CARGO_PROFILE_RELEASE_LTO="false", CARGO_PROFILE_RELEASE_CODEGEN_UNITS="16",
               CARGO_PROFILE_RELEASE_OPT_LEVEL="2")
    env.setdefault("CARGO_BUILD_JOBS", "6")
    sp.run([str(src / "scripts/install-custom.sh"), "--build-only"], check=True, env=env)
    stamp = read(["git", "-C", str(src), "log", "-1", "--format=%ct"])
    return package(work, work / "target/release/skwd-wall", f"{VERSION}+custom.git{stamp}.{revision[:8]}")


def package(work, binary, version):
    tree = work / "pkg"
    for directory in ["DEBIAN", "usr/bin", "usr/share/applications",
                      "usr/share/icons/hicolor/scalable/apps", "usr/share/doc/skwd-wall-custom"]:
        (tree / directory).mkdir(parents=True, exist_ok=True)
    shutil.copyfile(binary, tree / "usr/bin/skwd-wall-custom")
    (tree / "usr/bin/skwd-wall-custom").chmod(0o755)
    daemon = tree / "usr/bin/skwd-walld-custom"
    shutil.copyfile(binary.with_name("skwd-walld"), daemon)
    daemon.chmod(0o755)
    service = tree / "usr/share/skwd-wall-custom"
    service.mkdir(parents=True)
    shutil.copyfile(ROOT / "data/skwd-walld-package.conf", service / "skwd-walld.conf")
    shutil.copyfile(ROOT / "data/skwd-wall.svg", tree / "usr/share/icons/hicolor/scalable/apps/skwd-wall-custom.svg")
    doc = tree / "usr/share/doc/skwd-wall-custom"
    shutil.copyfile(ROOT / "LICENSE", doc / "copyright")
    shutil.copytree(ROOT / "LICENSES", doc / "LICENSES")
    shutil.copyfile(ROOT / "LICENSING.md", doc / "LICENSING.md")
    (tree / "usr/share/applications/skwd-wall-custom.desktop").write_text("""[Desktop Entry]
Type=Application
Name=Skwd Wall Custom
GenericName=Wallpaper Picker
Exec=/usr/bin/skwd-wall-custom
Icon=skwd-wall-custom
Terminal=false
Categories=Graphics;
Keywords=wallpaper;background;desktop;
StartupNotify=false
""")
    deps = ", ".join(f"{p} (= {VERSION})" for p in CORE)
    (tree / "DEBIAN/control").write_text(f"""Package: {CUSTOM}
Version: {version}
Architecture: amd64
Maintainer: Local Skwd Wall Custom build <local@localhost>
Depends: {deps}, libc6 (>= 2.39), libgcc-s1, libfontconfig1, libvulkan1, libwayland-client0, libxkbcommon0
Conflicts: {ORIGINAL}
Description: Skwd Wall Custom wallpaper picker for Plasma
""")
    path = work / "skwd-wall-custom.deb"
    sp.run(["dpkg-deb", "--root-owner-group", "-Zzstd", "--build", str(tree), str(path)], check=True)
    return path


def apt_plan(work, update):
    names = [] if update else CORE.copy()
    if not update and status("skwd-lens")[0] == "installed":
        names.append("skwd-lens")
    packages = [support_package(work, name) for name in names]
    packages.append(build(work))
    for name, path in zip(names + [CUSTOM], packages, strict=True):
        state, old = status(name)
        new = read(["dpkg-deb", "-f", str(path), "Version"])
        if state == "installed":
            require(sp.run(["dpkg", "--compare-versions", old, "le", new]).returncode == 0,
                    f"{name} {old} is newer. Stopping to avoid a downgrade.")
    args = ["install", *map(str, packages)]
    if not update and status(ORIGINAL)[0] not in ("not-installed", "config-files"):
        args.append(ORIGINAL + "-")
    return args


def validate_plan(output, update=False):
    changes = [line.split() for line in output.splitlines() if line.startswith(("Purg ", "Remv "))]
    extra = [row[1] for row in changes if update or row[1].split(":")[0] != ORIGINAL]
    require(not extra, f"APT would remove other packages: {extra}. Stopping.")


def xdg(key, default):
    base = Path(os.environ.get("XDG_" + key + "_HOME") or HOME / default)
    require(base.is_absolute() and base.resolve().is_relative_to(HOME),
            f"Nonstandard {key} path outside your home directory. Stopping.")
    return base.resolve()


def old_clones():
    # Never infer repository identity from a directory name alone.
    parents = [HOME, HOME / "Downloads", HOME / "Software", HOME / "Software/skwd-custom",
               HOME / "Software/skwd-wall"]
    for parent in parents:
        if not parent.is_dir() or parent.is_symlink():
            continue
        for path in sorted(parent.iterdir()):
            if path.is_symlink() or ROOT.is_relative_to(path) or not (path / ".git").is_dir():
                continue
            result = sp.run(["git", "config", "--file", str(path / ".git/config"),
                             "--get", "remote.origin.url"], capture_output=True, text=True)
            origin = result.stdout.strip().lower().removesuffix("/").removesuffix(".git")
            for prefix in ("https://github.com/", "git@github.com:", "ssh://git@github.com/"):
                if origin.startswith(prefix):
                    slug = origin[len(prefix):]
                    if slug in ("liixini/skwd-wall", "arjunmkandhan/skwd-wall-custom"):
                        yield path
                    elif parent == HOME / "Software/skwd-custom" and slug in (
                            "liixini/skwd-deck", "liixini/skwd-paper", "liixini/skwd-lens"):
                        yield path


def settings_and_files():
    cfg = xdg("CONFIG", ".config")
    share = xdg("DATA", ".local/share")
    cache = xdg("CACHE", ".cache")
    state = xdg("STATE", ".local/state")
    for variable, root in [("SKWD_WALL_V2_CONFIG", cfg), ("SKWD_WALL_V2_CACHE", cache)]:
        val = os.environ.get(variable)
        require(not val or Path(val).resolve() == (root / ORIGINAL).resolve(),
                f"Custom {variable} detected. Stopping to protect that location.")
    settings = cfg / ORIGINAL / "config.json"
    original = json.loads(settings.read_text()) if settings.is_file() else {}
    require(isinstance(original, dict), f"Invalid settings in {settings}")
    clean = {}
    folders = [HOME / "Pictures/Wallpapers", HOME / "Videos/Wallpapers"]
    for group, keys in [("paths", ["wallpaper", "videoWallpaper", "steamWorkshop", "steamWeAssets", "steam"]),
                        ("library", ["folders", "excludedFolders"])]:
        require(isinstance(original.get(group, {}), dict), f"Invalid {group} in {settings}")
        for key in keys:
            value = original.get(group, {}).get(key)
            if not value:
                continue
            values = value if isinstance(value, list) else [value]
            require(all(isinstance(x, str) for x in values), f"Check {group}.{key} in {settings}")
            clean.setdefault(group, {})[key] = value
            if key != "excludedFolders":
                folders.extend(Path(x).expanduser() for x in values if x.strip())

    # Only known Skwd paths are eligible. Never use a config-supplied folder as a removal target.
    candidates = [cfg / ORIGINAL, cache / ORIGINAL, share / ORIGINAL, state / ORIGINAL,
                  HOME / ".local/lib" / CUSTOM,
                  cfg / "systemd/user" / UNIT, cfg / "systemd/user" / (UNIT + ".d"),
                  cfg / "systemd/user/default.target.wants" / UNIT,
                  share / "metainfo/org.skwd.wall.v2.metainfo.xml",
                  share / "plasma/wallpapers/org.skwd.wall.plasma"]
    candidates.extend(HOME / ".local/bin" / name for name in BINARIES)
    for name in (ORIGINAL, CUSTOM):
        candidates += [share / "applications" / (name + ".desktop"),
                       cfg / "autostart" / (name + ".desktop"),
                       share / "icons/hicolor/scalable/apps" / (name + ".svg")]
    candidates.extend(share / "licenses" / name for name in [ORIGINAL, CUSTOM, *CORE, "skwd-lens"])
    candidates.extend(old_clones())
    downloads = HOME / "Software/skwd-wall"
    if downloads.is_dir() and not downloads.is_symlink():
        for file in downloads.iterdir():
            if (file.name.partition("_")[0] in [ORIGINAL, CUSTOM, *CORE, "skwd-lens",
                                                "skwd-lens-model", "skwd-drawing-model"]
                    and file.suffix == ".deb" and file.is_file()):
                candidates.append(file)
    selected = []
    for p in sorted(set(candidates), key=lambda item: (len(item.parts), str(item))):
        if any(p.is_relative_to(parent) for parent in selected):
            continue
        if not os.path.lexists(p):
            continue
        require(p.parent.resolve().is_relative_to(HOME) and p.parent.resolve() == p.parent,
                f"Unexpected parent symlink at {p}. Nothing moved.")
        require(not os.path.ismount(p) and p.lstat().st_dev == HOME.stat().st_dev,
                f"Separate filesystem at {p}. Nothing moved.")
        require(not ROOT.is_relative_to(p), "Run this from a dedicated new checkout.")
        for folder in folders:
            require(not folder.resolve().is_relative_to(p.resolve()) and
                    not folder.absolute().is_relative_to(p),
                    f"Wallpaper library {folder} overlaps {p}. Nothing moved.")
        selected.append(p)
    return settings, clean, selected


def active_pickers():
    matches = []
    for entry in Path("/proc").glob("[0-9]*"):
        try:
            if entry.stat().st_uid != os.getuid():
                continue
            exe = (entry / "exe").readlink()
            if exe.name.removesuffix(" (deleted)") in (CUSTOM, ORIGINAL, "skwd-wall"):
                matches.append(str(exe))
        except OSError:
            pass
    return matches


def relocate(files, backup, moved):
    for src in files:
        dest = backup / src.relative_to(HOME)
        dest.parent.mkdir(parents=True, exist_ok=True)
        src.rename(dest)
        moved.append((src, dest))


def undo(moved):
    for src, dest in reversed(moved):
        if not os.path.lexists(src):
            src.parent.mkdir(parents=True, exist_ok=True)
            dest.rename(src)
        else:
            print("Kept backup because a replacement exists:", dest)


def write_folders(settings, clean):
    if clean:
        settings.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with settings.open("x") as out:
            json.dump(clean, out, indent=2, ensure_ascii=False)
            out.write("\n")


def activate_daemon():
    sp.run(["sh", str(ROOT / "scripts/activate-daemon.sh"),
            "/usr/share/skwd-wall-custom/skwd-walld.conf"], check=True)


def switch(args, settings, clean, files):
    sp.run(["sudo", "-v"], check=True)
    probe = sp.run(SERVICE + ["show", UNIT, "-p", "LoadState", "--value"],
                   stdout=sp.PIPE, env=ENV, text=True)
    loaded = probe.stdout.strip()
    require(loaded == "not-found" or (probe.returncode == 0 and loaded),
            "Could not reach your systemd user session. Nothing moved.")
    running = sp.run(SERVICE + ["is-active", "--quiet", UNIT]).returncode == 0
    backup = Path(tempfile.mkdtemp(prefix=time.strftime("Skwd-backup-%Y%m%d-%H%M%S-"), dir=HOME))
    print("Private backup:", backup, flush=True)
    moved = []
    if loaded != "not-found":
        sp.run(SERVICE + ["stop", UNIT], check=True)
    try:
        require(settings_and_files() == (settings, clean, files),
                "Skwd files changed while stopping. Run the installer again.")
        require(not active_pickers(), "Close the picker with Esc and retry.")
        relocate(files, backup, moved)
        sp.run(["sudo", *APT, *args], check=True)
    except BaseException:
        undo(moved)
        sp.run(SERVICE + ["daemon-reload"], check=False)
        if running:
            sp.run(SERVICE + ["start", UNIT], check=False)
        raise
    if status(ORIGINAL)[0] == "config-files":
        sp.run(["sudo", "dpkg", "--purge", ORIGINAL], check=True)
    write_folders(settings, clean)
    activate_daemon()
    sp.run(SERVICE + ["enable", "--now", UNIT], check=True)
    sp.run(SERVICE + ["is-active", UNIT], check=True)
    sp.run(["/usr/bin/skwd-wall-custom", "--version"], check=True)
    require(status(CUSTOM)[0] == "installed" and status(ORIGINAL)[0] != "installed",
            "Unexpected picker package state. Check dpkg -l 'skwd*'.")
    print("Ready. Open Skwd Wall Custom or run skwd-wall-custom.")
    print("Keep this backup until your wallpaper collection is verified:", backup)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--preview", action="store_true", help="list local files and packages only")
    modes.add_argument("--reset", action="store_true", help="build, preview, then switch after confirmation")
    modes.add_argument("--update", action="store_true", help="rebuild the custom package without resetting")
    options = parser.parse_args()
    require(os.geteuid() != 0, "Run as your desktop user, without sudo.")
    require(read(["dpkg", "--print-architecture"]) == "amd64", "This build requires amd64.")
    if options.update:
        require(status(CUSTOM)[0] == "installed" and status(ORIGINAL)[0] != "installed",
                "Install the custom-only package with --reset first.")
    else:
        settings, clean, files = settings_and_files()
        print("Wallpaper folder settings to keep:", json.dumps(clean, ensure_ascii=False))
        print("Skwd files and old clones to move to a dated backup:")
        for path in files:
            print(" ", path)
        for name in [ORIGINAL, CUSTOM, *CORE, "skwd-lens"]:
            print(name, *status(name))
        if options.preview:
            print("Local preview only. No changes made.")
            return
    for tool in ("systemctl", "sudo", "git", "curl", "cargo", "pkg-config"):
        require(shutil.which(tool), f"Missing {tool}. See the Kubuntu prerequisites in README.md.")
    require(os.environ.get("XDG_SESSION_TYPE") == "wayland", "Run in your Plasma Wayland session.")
    require("KDE" in os.getenv("XDG_CURRENT_DESKTOP", "").upper() or os.getenv("KDE_FULL_SESSION"),
            "Please run this from KDE Plasma.")
    require(not active_pickers(), "Close the existing picker with Esc first. The eye only hides it.")
    with tempfile.TemporaryDirectory(prefix=".skwd-build-", dir=HOME) as directory:
        args = apt_plan(Path(directory), options.update)
        plan = sp.run([APT[0], "-s", *APT[1:], *args], stdout=sp.PIPE, env=ENV, text=True)
        print(plan.stdout, flush=True)
        require(plan.returncode == 0, "APT could not prepare the install. Old installation unchanged.")
        validate_plan(plan.stdout, options.update)
        require(not active_pickers(), "Close the picker with Esc first.")
        if options.update:
            sp.run(["sudo", *APT, *args], check=True)
            activate_daemon()
            sp.run(["/usr/bin/skwd-wall-custom", "--version"], check=True)
        elif input("Reset Skwd settings and switch to the custom picker? Type RESET: ").strip() == "RESET":
            switch(args, settings, clean, files)
        else:
            print("Cancelled. Old installation unchanged.")


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, ValueError, OSError, sp.CalledProcessError, EOFError, KeyboardInterrupt) as error:
        sys.exit("Stopped. " + str(error))
