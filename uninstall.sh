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
echo 'Removed SWeLL. Profiles, backups, logs and the Vulkan bridge have been kept.'
