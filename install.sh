#!/bin/bash
set -eu
source_dir=''
if (( $# )); then
    if [[ $# != 2 || $1 != --import || ! -d $2 ]]; then
        echo 'Usage: bash install.sh [--import PROFILE_DIRECTORY]' >&2
        exit 2
    fi
    source_dir=$(realpath -- "$2")
fi
cd -- "$(dirname -- "$0")"
bin="$HOME/.local/bin"
cfg="${XDG_CONFIG_HOME:-$HOME/.config}/swell"
mkdir -p "$bin" "$cfg"
target=$bin/swell
if [[ -e $target || -L $target ]]; then
    if [[ ! -f $target ]] || ! head -c 1024 "$target" | grep -qF 'SWeLL - Steam Wayland Layer Loader'; then
        echo "Unrecognized existing command at $target. Installation stopped." >&2
        exit 1
    fi
    old=$(mktemp "$bin/swell.backup.XXXXXX")
    cp -pL -- "$target" "$old"
    echo "Backup: $old"
fi
copy_profile() {
    local name=${1##*/}
    [[ $name =~ ^[0-9]+\.conf$ && -f $1 && ! -L $1 ]] || return 0
    if [[ -e $cfg/$name || -L $cfg/$name ]]; then
        echo "Kept existing $cfg/$name"
    else
        (umask 077; set -C; cat -- "$1" > "$cfg/$name")
        echo "Installed $cfg/$name"
    fi
}
if [[ -n $source_dir ]]; then
    for profile in "$source_dir"/*.conf; do copy_profile "$profile"; done
fi
tmp=$(mktemp "$bin/.swell.XXXXXX")
trap 'rm -f -- "$tmp"' EXIT
install -m755 swell "$tmp"
mv -Tf -- "$tmp" "$target"
echo "Installed $target"
