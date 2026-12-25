#!/bin/bash
set -eu
target=$HOME/.local/bin/swell
if [[ ! -e $target && ! -L $target ]]; then
    echo 'SWeLL is already absent.'
    exit 0
fi
if [[ -L $target || ! -f $target ]] || ! head -c 1024 "$target" | grep -qF 'SWeLL - Steam Wayland Layer Loader'; then
    echo "Refusing to remove an unrecognized file or symlink at $target." >&2
    exit 1
fi
rm -- "$target"
helper=$HOME/.local/lib/swell/bridge.py
if [[ -f $helper && ! -L $helper ]] && head -n 1 "$helper" | grep -qF 'SWeLL bridge bootstrap'; then
    rm -- "$helper"
fi
helper=$HOME/.local/lib/swell/profiles.py
if [[ -f $helper && ! -L $helper ]] && head -n 1 "$helper" | grep -Fxq '# SWeLL profiles helper'; then
    rm -- "$helper"
fi
helper=$HOME/.local/lib/swell/doctor.py
if [[ -f $helper && ! -L $helper ]] && head -n 1 "$helper" | grep -qF 'SWeLL doctor'; then
    rm -- "$helper"
    rmdir "${helper%/*}" 2>/dev/null || :
fi
echo 'Removed SWeLL. Profiles, backups, logs and the Vulkan bridge have been kept.'
