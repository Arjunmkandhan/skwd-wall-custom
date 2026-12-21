#!/bin/sh
# Select the matching daemon for this user only. Leave other overrides alone.
set -eu
unit=skwd-walld.service
dir="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user/$unit.d"
link="$dir/90-skwd-wall-custom.conf"
local_conf="$HOME/.local/lib/skwd-wall-custom/skwd-walld.conf"
package_conf=/usr/share/skwd-wall-custom/skwd-walld.conf
case "$1" in
    "$local_conf"|"$package_conf") test -f "$1" ;;
    *) exit 1 ;;
esac
mkdir -p "$dir"
previous=
if [ -e "$link" ] || [ -L "$link" ]; then
    previous=$(readlink "$link" || true)
    case "$previous" in
        "$local_conf"|"$package_conf") ;;
        *) echo "Refusing to replace an unrelated override: $link" >&2; exit 1 ;;
    esac
fi
ln -sfnT "$1" "$link"
if systemctl --user daemon-reload && systemctl --user try-restart "$unit"; then
    exit 0
fi

# Restore only the override this invocation changed.
if [ -n "$previous" ]; then
    ln -sfnT "$previous" "$link"
else
    rm -f -- "$link"
fi
systemctl --user daemon-reload || true
echo "Could not activate the custom wallpaper daemon. Check systemctl --user status $unit." >&2
exit 1
