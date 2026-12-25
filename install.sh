#!/bin/bash
set -eu
source_dir=''
bridge=0 packages=0 plan=0
opts=()
while (( $# )); do
    case $1 in
        --import)
            [[ $# -ge 2 && -d $2 ]] || { echo 'Expected profile directory after --import' >&2; exit 2; }
            source_dir=$(realpath -- "$2"); shift ;;
        --with-bridge) bridge=1 ;;
        --install-deps) packages=1; bridge=1 ;;
        --verbose) opts+=(--verbose) ;;
        --plan) plan=1; bridge=1 ;;
        --help|-h)
            echo 'Usage: bash install.sh [--import DIR] [--with-bridge] [--install-deps] [--plan] [--verbose]'
            echo 'Default: install only SWeLL. --plan checks without writing. --install-deps includes the bridge.'
            exit 0 ;;
        *) echo "Unknown option: $1. Try --help." >&2; exit 2 ;;
    esac
    shift
done
if (( bridge )); then
    if ! command -v python3 >/dev/null || ! python3 -IB -c 'import sys; sys.exit(sys.version_info < (3, 10))'; then
        echo 'Bridge setup requires Python 3.10 or newer as python3. See docs/installation.md.' >&2
        exit 1
    fi
    if (( plan )); then
        python3 -IB "$(dirname -- "$0")/scripts/bridge.py" --plan "${opts[@]}"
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
profile_helper="${helper%/*}/profiles.py"
if [[ -e $profile_helper || -L $profile_helper ]]; then
    if [[ -L $profile_helper || ! -f $profile_helper ]] || ! head -n 1 "$profile_helper" | grep -Fxq '# SWeLL profiles helper'; then
        echo "Refusing to replace unrelated file at $profile_helper" >&2
        exit 1
    fi
fi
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
    if (( packages )); then opts+=(--install-deps); fi
    python3 -IB scripts/bridge.py "${opts[@]}"
fi
if [[ -e $target ]]; then
    old=$(mktemp "$bin/swell.backup.XXXXXX")
    cp -pL -- "$target" "$old"
    echo "Backup: $old"
fi
# Use string keys even for legacy numeric filenames. Never coerce an ID
# into an arithmetic subscript or use a descriptive name as a shell key.
import_id() {
    local name=${1##*/} pattern=' - ([1-9][0-9]*)\.conf$'
    if [[ $name =~ ^([0-9]+)\.conf$ || $name =~ $pattern ]]; then
        ident=${BASH_REMATCH[1]}
    else
        return 1
    fi
}
import_profiles() (
    local LC_ALL=C profile ident name
    local -A occupied=() sources=() duplicates=()
    unset GLOBIGNORE
    set +f
    shopt -u failglob nocaseglob nocasematch
    shopt -s nullglob dotglob
    for profile in "$cfg" "$source_dir"; do
        if [[ ! -r $profile || ! -x $profile ]]; then
            printf 'Cannot inspect profile directory %q\n' "$profile" >&2
            exit 1
        fi
    done
    for profile in "$cfg"/*.conf; do
        import_id "$profile" || continue
        occupied[$ident]=1
    done
    for profile in "$source_dir"/*.conf; do
        import_id "$profile" || continue
        if [[ ${sources[$ident]+present} ]]; then duplicates[$ident]=1; fi
        sources[$ident]=$profile
    done
    for ident in "${!sources[@]}"; do
        profile=${sources[$ident]}
        name=${profile##*/}
        if [[ ${duplicates[$ident]+present} ]]; then
            printf 'Skipped duplicate source profiles for %s\n' "$ident" >&2
        elif [[ ${occupied[$ident]+present} || -e $cfg/$name || -L $cfg/$name ]]; then
            printf 'Kept existing profile for %s\n' "$ident"
        elif [[ -f $profile && ! -L $profile ]]; then
            (
                umask 077
                staged=$(mktemp "$cfg/.import.XXXXXX")
                trap 'rm -f -- "$staged"' EXIT
                cat -- "$profile" > "$staged"
                # Publish only a complete file. Even a late symlink to a
                # directory must cause a collision, never redirect the link.
                ln -T -- "$staged" "$cfg/$name"
            )
            printf 'Installed %q\n' "$cfg/$name"
        fi
    done
)
if [[ -n $source_dir ]]; then import_profiles; fi
mkdir -p "${helper%/*}"
ptmp=$(mktemp "${helper%/*}/.profiles.XXXXXX")
htmp=$(mktemp "${helper%/*}/.doctor.XXXXXX")
tmp=$(mktemp "$bin/.swell.XXXXXX")
btmp=$(mktemp "${helper%/*}/.bridge.XXXXXX")
trap 'rm -f -- "$ptmp" "$tmp" "$htmp" "$btmp"' EXIT
install -m755 swell "$tmp"
install -m644 scripts/profiles.py "$ptmp"
install -m644 scripts/doctor.py "$htmp"
install -m644 scripts/bridge.py "$btmp"
mv -Tf -- "$btmp" "$bridge_helper"
mv -Tf -- "$ptmp" "$profile_helper"
mv -Tf -- "$htmp" "$helper"
mv -Tf -- "$tmp" "$target"
printf '\n%s — Installation complete\n' "$("$target" --version)"
echo "  Wrapper installed at $target"
echo '  Existing profiles preserved'
if (( bridge )); then
    echo '  64-bit Vulkan bridge verified'
    echo '  Steam Launch Options for a game with no other arguments'
    if [[ $(type -P swell || true) == "$target" ]]; then
        echo '    swell %command%'
    else
        # Print the literal HOME reference for Steam to expand.
        # shellcheck disable=SC2016
        echo '    "$HOME/.local/bin/swell" %command%'
    fi
    echo '  Test Shift+Tab and your controller layout in the game.'
else
    echo "  Bridge unchanged. For first-time setup run bash install.sh --plan"
fi
echo '  Check your setup with ~/.local/bin/swell --doctor'
echo
echo 'Native Wayland. Full Steam Ahead.'
