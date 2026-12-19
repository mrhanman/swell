#!/bin/bash
set -eu
source_dir=''
bridge=0 packages=0 plan=0
while (( $# )); do
    case $1 in
        --import)
            [[ $# -ge 2 && -d $2 ]] || { echo 'Expected profile directory after --import' >&2; exit 2; }
            source_dir=$(realpath -- "$2"); shift ;;
        --with-bridge) bridge=1 ;;
        --install-deps) packages=1; bridge=1 ;;
        --plan) plan=1; bridge=1 ;;
        --help|-h)
            echo 'Usage: bash install.sh [--import DIR] [--with-bridge] [--install-deps] [--plan]'
            echo 'Default: install only SWeLL. --plan checks without writing. --install-deps includes the bridge.'
            exit 0 ;;
        *) echo "Unknown option: $1. Try --help." >&2; exit 2 ;;
    esac
    shift
done
if (( bridge )); then
    if ! command -v python3 >/dev/null; then
        echo 'Bridge setup needs Python 3. On Arch or CachyOS run sudo pacman -S --needed python' >&2
        exit 1
    fi
    if (( plan )); then
        python3 "$(dirname -- "$0")/scripts/bridge.py" --plan
        exit
    fi
fi
cd -- "$(dirname -- "$0")"
bin="$HOME/.local/bin"
cfg="${XDG_CONFIG_HOME:-$HOME/.config}/swell"
mkdir -p "$bin" "$cfg"
target=$bin/swell
helper="$HOME/.local/lib/swell/doctor.py"
bridge_helper="${helper%/*}/bridge.py"
if [[ -e $bridge_helper || -L $bridge_helper ]]; then
    if [[ -L $bridge_helper || ! -f $bridge_helper ]] || ! head -n 1 "$bridge_helper" | grep -qF 'SWeLL bridge bootstrap'; then
        echo "Refusing to replace unrelated file at $bridge_helper" >&2
        exit 1
    fi
fi
if [[ -e $helper || -L $helper ]]; then
    if [[ -L $helper || ! -f $helper ]] || ! head -n 1 "$helper" | grep -qF 'SWeLL doctor'; then
        echo "Refusing to replace unrelated file at $helper" >&2
        exit 1
    fi
fi
if [[ -e $target || -L $target ]]; then
    if [[ ! -f $target ]] || ! head -c 1024 "$target" | grep -qF 'SWeLL - Steam Wayland Layer Loader'; then
        echo "Unrecognized existing command at $target. Installation stopped." >&2
        exit 1
    fi
fi
if (( bridge )); then
    opts=()
    if (( packages )); then opts+=(--install-deps); fi
    python3 scripts/bridge.py "${opts[@]}"
fi
if [[ -e $target ]]; then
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
mkdir -p "${helper%/*}"
htmp=$(mktemp "${helper%/*}/.doctor.XXXXXX")
tmp=$(mktemp "$bin/.swell.XXXXXX")
btmp=$(mktemp "${helper%/*}/.bridge.XXXXXX")
trap 'rm -f -- "$tmp" "$htmp" "$btmp"' EXIT
install -m755 swell "$tmp"
install -m644 scripts/doctor.py "$htmp"
install -m644 scripts/bridge.py "$btmp"
mv -Tf -- "$btmp" "$bridge_helper"
mv -Tf -- "$htmp" "$helper"
mv -Tf -- "$tmp" "$target"
echo "Installed $target"
