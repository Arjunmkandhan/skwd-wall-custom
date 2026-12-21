#!/bin/sh
# Build the picker and matching daemon without modifying packaged binaries.
set -eu
cd "$(dirname "$0")/.."

case "${1:-}" in
    '') profile=release; build_flag=--release ;;
    --build-only) profile=release; build_flag=--release ;;
    --debug) profile=debug; build_flag= ;;
    --test-deck) profile=release; build_flag=--release ;;
    *) echo "Usage: $0 [--debug|--build-only|--test-deck]" >&2; exit 2 ;;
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

# Patch a disposable checkout. The caller's pinned sources remain pristine.
build_deck() (
    set -eu
    work=$(mktemp -d)
    trap 'rm -rf -- "$work"' EXIT
    git clone -q --no-local --depth 1 ../skwd-deck "$work/skwd-deck"
    test "$(git -C "$work/skwd-deck" rev-parse HEAD)" = "$(git -C ../skwd-deck rev-parse HEAD)"
    ln -s "$(cd ../skwd-paper && pwd)" "$work/skwd-paper"
    ln -s "$(cd ../skwd-lens && pwd)" "$work/skwd-lens"
    git -C "$work/skwd-deck" apply "$PWD/scripts/deck-lock-video.patch"
    git -C "$work/skwd-deck" apply "$PWD/scripts/deck-youtube-clips.patch"
    cp src/contracts/browser/clip_time.rs "$work/skwd-deck/crates/skwd-walld/src/infrastructure/youtube_download/clip_time.rs"
    manifest="$work/skwd-deck/Cargo.toml"
    cargo build --manifest-path "$manifest" --locked $build_flag --target-dir "$target" -p skwd-walld
    if [ "${1:-}" = --test-deck ]; then
        cargo test --manifest-path "$manifest" --locked --release --target-dir "$target" \
            -p skwd-wall-core --features daemon -p skwd-walld --lib --bin skwd-walld fixed_lock_video
        cargo test --manifest-path "$manifest" --locked --release --target-dir "$target" \
            -p skwd-walld --bin skwd-walld youtube
        # The Plasma test harness also locates the suite's media scanner here.
        scanner=$(command -v skwd-wall-scan) || { echo "Install skwd-deck for the scanner." >&2; exit 1; }
        mkdir "$work/bin"
        ln -s "$scanner" "$work/bin/skwd-wall-scan"
        ln -s "$(cd "$target/release" && pwd)/skwd-walld" "$work/bin/skwd-walld"
        SKWD_E2E_BIN_DIR="$work/bin" cargo test --manifest-path "$manifest" \
            --locked --release --target-dir "$target" -p skwd-e2e --test plasma -- \
            --ignored fixed_lock_video
    fi
)
target=${CARGO_TARGET_DIR:-target}
build_deck "${1:-}"
if [ "${1:-}" = --test-deck ]; then exit 0; fi

cargo build --locked $build_flag --bin skwd-wall
binary="$target/$profile/skwd-wall"
"$binary" --version

if [ "${1:-}" = --build-only ]; then exit 0; fi

app="$HOME/.local/lib/skwd-wall-custom"
bin="$HOME/.local/bin"
menu="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
mkdir -p "$app" "$bin" "$menu"
# Some existing integrations locate their companion executables beside the picker.
for helper in skwd-helm skwd-wall-scan skwd-wall-vk skwd-lens skwd-wall-effects skwd-paper-v2 skwd-wall-still skwd-wall-draw; do
    if path=$(command -v "$helper"); then
        ln -sfn "$path" "$app/$helper"
    fi
done
stage=$(mktemp -d "$app/.install.XXXXXXXX")
trap 'rm -f "$stage/skwd-walld-custom" "$stage/skwd-wall-custom" "$stage/skwd-wall-custom.desktop"; rmdir "$stage"' EXIT
install -m 755 "$target/$profile/skwd-walld" "$stage/skwd-walld-custom"
mv -f "$stage/skwd-walld-custom" "$app/skwd-walld-custom"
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
install -m 644 data/skwd-walld-local.conf "$app/skwd-walld.conf"
sh scripts/activate-daemon.sh "$app/skwd-walld.conf"
echo "Close any open picker with Esc, then launch Skwd Wall Custom or $bin/skwd-wall-custom."
