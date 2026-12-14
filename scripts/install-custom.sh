#!/bin/sh
# Build the fork alongside an existing Skwd suite. Never change packaged files.
set -eu
cd "$(dirname "$0")/.."

case "${1:-}" in
    '') profile=release; build_flag=--release ;;
    --build-only) profile=release; build_flag=--release ;;
    --debug) profile=debug; build_flag= ;;
    *) echo "Usage: $0 [--debug|--build-only]" >&2; exit 2 ;;
esac

for program in git cargo pkg-config; do
    command -v "$program" >/dev/null || { echo "Missing $program" >&2; exit 1; }
done
pkg-config --exists xkbcommon || { echo "Install libxkbcommon-dev first." >&2; exit 1; }

# These path dependencies ship in separate repositories. Refuse to reset,
# clean or change an existing checkout, even if its version differs.
ensure_source() {
    name=$1
    revision=$2
    dir="../$name"
    if [ ! -e "$dir" ]; then
        git clone --depth 1 --branch v1.0.0-beta.29 "https://github.com/liixini/$name.git" "$dir"
    fi
    if [ "$(git -C "$dir" rev-parse HEAD)" != "$revision" ] ||
       [ -n "$(git -C "$dir" status --porcelain --untracked-files=no)" ]; then
        echo "Expected a clean $name at $revision. Use a separate parent directory for this fork." >&2
        exit 1
    fi
}

ensure_source skwd-deck 2f7ea97a6e3a9c3802696fa94313740da16c5303
ensure_source skwd-paper ab6d71d6abaeb0f519003c11ff968c9dc296ed11
ensure_source skwd-lens 639736f2fbffd6797f9218af001eb7f438dad0ad

cargo build --locked $build_flag --bin skwd-wall
binary="${CARGO_TARGET_DIR:-target}/$profile/skwd-wall"
"$binary" --version

if [ "${1:-}" = --build-only ]; then exit 0; fi

app="$HOME/.local/lib/skwd-wall-custom"
bin="$HOME/.local/bin"
menu="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
mkdir -p "$app" "$bin" "$menu"
# Some existing integrations locate their companion executables beside the picker.
for helper in skwd-helm skwd-wall-scan skwd-wall-vk skwd-lens; do
    if path=$(command -v "$helper"); then
        ln -sfn "$path" "$app/$helper"
    fi
done
stage=$(mktemp -d "$app/.install.XXXXXXXX")
trap 'rm -f "$stage/skwd-wall-custom" "$stage/skwd-wall-custom.desktop"; rmdir "$stage"' EXIT
install -m 755 "$binary" "$stage/skwd-wall-custom"
mv -f "$stage/skwd-wall-custom" "$app/skwd-wall-custom"
ln -sfn "$app/skwd-wall-custom" "$bin/skwd-wall-custom"
cat > "$stage/skwd-wall-custom.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Skwd Wall Custom
GenericName=Wallpaper Picker
Exec="$app/skwd-wall-custom"
Icon=skwd-wall-v2
Terminal=false
Categories=Graphics;
Keywords=wallpaper;background;desktop;
StartupNotify=false
EOF
install -m 644 "$stage/skwd-wall-custom.desktop" "$menu/skwd-wall-custom.desktop"
echo "Close any open picker with Esc, then launch Skwd Wall Custom or $bin/skwd-wall-custom."
