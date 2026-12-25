#!/bin/bash
set -eu
cd "$(dirname "$0")/.."
root=$(mktemp -d)
pid=''
cleanup() {
    status=$?
    if (( status )) && [[ -f $root/test.log ]]; then cat "$root/test.log" >&3; fi
    if [[ -n $pid ]]; then kill "$pid" 2>/dev/null || true; fi
    rm -rf -- "$root"
}
exec 3>&1
trap cleanup EXIT
export HOME="$root" SteamAppId=1234567890 SteamGameId=12345
unset XDG_CONFIG_HOME XDG_DATA_HOME XDG_CACHE_HOME VK_LAYER_PATH STEAM_ROOT
export VK_ADD_LAYER_PATH=/example
if [[ -z ${SWELL_TEST_VERBOSE:-} ]]; then
    exec >"$root/test.log" 2>&1
fi
bash install.sh
w=$HOME/.local/bin/swell
mkdir -p "$HOME/Test Folder"
(cd "$HOME/Test Folder" && exec sleep 60) &
pid=$!
"$w" --identify | grep -F "$SteamAppId.conf"
"$w" --create-profile "$pid"
file=$HOME/.config/swell/$SteamAppId.conf
grep -Fx '# cwd=~/Test Folder' "$file"
grep -Fx "# exec=$(readlink /proc/$pid/exe)" "$file"
XDG_CONFIG_HOME="$root/alternate" "$w" --dry-run --create-profile "$pid" --name "Test Game"
[[ ! -e $root/alternate ]]
XDG_CONFIG_HOME="$root/alternate" "$w" --create-profile "$pid" --name "Test Game"
cmp "$file" "$root/alternate/swell/Test Game - $SteamAppId.conf"
"$w" --dry-run --rename-profile "$SteamAppId" "Test Game"
"$w" --rename-profile "$SteamAppId" "Test Game"
"$w" --rename-profile "$SteamAppId" --numeric
"$w" --diagnose-app "$SteamAppId" | grep -F "PID $pid sleep"
"$w" --diagnose "$pid"
"$w" --dry-run echo original | grep 'Command: echo original'
mkdir -p "$HOME/Game Folder" "$HOME/.local/share/vulkan/explicit_layer.d"
# Profile environment regressions
failures=0
check_profile() {
    if ! "$@"; then
        echo "[FAIL] $1" >&3
        failures=$((failures + 1))
    fi
}
unset_debug() {
    echo 'unset=debug' >"$file"
    debug=inherited "$w" /bin/bash -c '[[ ! -v debug ]]'
}
manifest_collision() {
    # Leave HOME expansion to the profile parser.
    # shellcheck disable=SC2016
    printf '%s\n' 'env.original_data=/some/path' 'env.XDG_DATA_HOME=$HOME/custom' >"$file"
    "$w" /bin/bash -c '[[ $original_data == /some/path &&
        $VK_ADD_LAYER_PATH == "$HOME/.local/share/vulkan/explicit_layer.d:/example" ]]'
}
internal_names() {
    cat >"$file" <<'PROFILE'
env.changes=literal value
env.entry=last
env.layers=custom
env.dry=1
env.debug=off
env.SAMPLE=first
unset=SAMPLE
env.SAMPLE=
env.LITERAL=a b=$(false) *
PROFILE
    "$w" /bin/bash -c '[[ $changes == "literal value" && $entry == last &&
        $layers == custom && $dry == 1 && $debug == off && -v SAMPLE && -z $SAMPLE &&
        $LITERAL == "a b=\$(false) *" ]]'
}
effective_preview() {
    cat >"$file" <<'PROFILE'
sdl=wayland
env.VK_INSTANCE_LAYERS=discard
unset=VK_INSTANCE_LAYERS
env.VK_INSTANCE_LAYERS=VK_LAYER_TEST_custom
env.SDL_VIDEO_DRIVER=x11
unset=SDL_VIDEODRIVER
env.PRIVATE=secret-marker
PROFILE
    local preview
    preview=$("$w" --dry-run /bin/false) &&
    [[ $preview != *secret-marker* ]] &&
    grep -Fx 'Layers: VK_LAYER_TEST_custom' <<<"$preview" &&
    grep -Fx 'SDL_VIDEO_DRIVER: x11' <<<"$preview" &&
    grep -Fx 'SDL_VIDEODRIVER: <unset>' <<<"$preview" &&
    "$w" /bin/bash -c '[[ $VK_INSTANCE_LAYERS == VK_LAYER_TEST_custom &&
        $SDL_VIDEO_DRIVER == x11 && ! -v SDL_VIDEODRIVER ]]' || return 1
    printf '%s\n' 'unset=VK_INSTANCE_LAYERS' 'env.SDL_VIDEO_DRIVER=' >>"$file"
    preview=$("$w" --dry-run /bin/false) &&
    grep -Fx 'Layers: <unset>' <<<"$preview" &&
    grep -Fx 'SDL_VIDEO_DRIVER: <empty>' <<<"$preview" &&
    "$w" /bin/bash -c '[[ ! -v VK_INSTANCE_LAYERS && -v SDL_VIDEO_DRIVER && -z $SDL_VIDEO_DRIVER ]]'
}
# A direct interpreter preserves the launch environment even under an alias.
cat >"$root/probe" <<'PYTHON'
#!/usr/bin/python3 -I
import os
import sys

expected = ["<%s>", "a b", "", "$(false)"]
errors = []
if sys.argv[1:] != expected:
    errors.append(f"expected arguments {expected!r}, got {sys.argv[1:]!r}")
if "PWD" in os.environ:
    errors.append("expected PWD to be absent, found it set")
if os.environ.get("SHLVL") != "42":
    errors.append(f"expected SHLVL='42', got {os.environ.get('SHLVL')!r}")
if errors:
    sys.exit(f"{sys.argv[0]}: " + "; ".join(errors))
sys.exit(23)  # Check propagation of a distinct nonzero status.
PYTHON
chmod +x "$root/probe"
for alias_name in pr=obe - print=values; do
    ln -s "$root/probe" "$root/$alias_name"
done
run_probe() {
    local status=0
    # The last argument must reach the probe as literal text.
    # shellcheck disable=SC2016
    PATH="$root:$PATH" "$w" -- "$1" '<%s>' 'a b' '' '$(false)' || status=$?
    if (( status != 23 )); then
        printf '%s: expected probe status 23, got %s\n' "$1" "$status" >&3
        return 1
    fi
}
literal_launch() {
    cat >"$file" <<'PROFILE'
env.SDL_VIDEO_DRIVER=private marker
env.VK_INSTANCE_LAYERS=/private/marker
env.child=child value
env.changed=changed value
env.assignments=assignment value
unset=removals
unset=PWD
env.SHLVL=42
PROFILE
    local preview
    preview=$("$w" --dry-run /bin/false) &&
    [[ $preview != *marker* ]] &&
    run_probe "$root/print=values" &&
    "$w" /bin/bash -c '[[ $child == "child value" && $changed == "changed value" &&
        $assignments == "assignment value" && ! -v removals &&
        $SDL_VIDEO_DRIVER == "private marker" && $VK_INSTANCE_LAYERS == /private/marker ]]'
}
printf '%s\n' 'unset=PWD' 'env.SHLVL=42' >"$file"
check_profile run_probe probe
check_profile run_probe pr=obe
check_profile run_probe -
check_profile literal_launch
check_profile unset_debug
check_profile manifest_collision
check_profile internal_names
check_profile effective_preview
(( failures == 0 )) || exit 1
echo '[PASS] Profile environment regressions' >&3
cat >"$file" <<'PROFILE'
cwd=~/Game Folder
env.XDG_DATA_HOME=$HOME/data
exec=./demo
args=--fullscreen
PROFILE
cat >"$HOME/Game Folder/demo" <<'APP'
#!/bin/bash
set -eu
[[ $PWD == "$HOME/Game Folder" && $XDG_DATA_HOME == "$HOME/data" ]]
[[ $VK_ADD_LAYER_PATH == "$HOME/.local/share/vulkan/explicit_layer.d:/example" ]]
[[ $# == 1 && $1 == --fullscreen ]]
APP
chmod +x "$HOME/Game Folder/demo"
if "$w" --create-profile "$pid" 2>/dev/null; then exit 1; fi
bash install.sh
"$w" --dry-run ignored | grep 'Command: ./demo --fullscreen'
"$w" ignored
"$w" --no-profile true
# Write literal command substitution text to the profile.
# shellcheck disable=SC2016
printf '%s\n' 'args=a b' 'args=$(echo bad)' 'args=' > "$file"
# Expect the literal text back from the launcher.
# shellcheck disable=SC2016
[[ $("$w" printf '<%s>' first) == '<first><a b><$(echo bad)><>' ]]
mkdir -p "$HOME/.local/share/Steam/steamrt64" "$HOME/Games/WhiteRecomp"
touch "$HOME/.local/share/Steam/steamrt64/gameoverlayrenderer.so"
cp /bin/true "$HOME/Games/WhiteRecomp/WhiteRecomp"
cp examples/whiterecomp.conf "$HOME/.config/swell/292120.conf"
SteamAppId=292120 "$w" --dry-run | grep -Fx 'Command: ./WhiteRecomp'
grep -Fx 'env.XRC_ALLOW_VK_LAYERS=1' "$HOME/.config/swell/292120.conf"
mkdir -p "$HOME/Games/reNut"
cp /bin/true "$HOME/Games/reNut/renut-x86_64.AppImage"
cp examples/renut.conf "$file"
"$w" --dry-run ignored --extra | grep -Fx 'Command: ./renut-x86_64.AppImage'
cp examples/native-sdl.conf "$file"
"$w" /bin/bash -c '[[ $SDL_VIDEODRIVER == wayland && $SDL_VIDEO_DRIVER == wayland && $1 == "keep me" ]]' demo "keep me"
cp examples/proton-wayland.conf "$file"
env -u PROTON_ENABLE_HDR "$w" /bin/bash -c '[[ $PROTON_ENABLE_WAYLAND == 1 && ! -v PROTON_ENABLE_HDR && $1 == original ]]' demo original
cp examples/custom-data.conf "$file"
"$w" /bin/bash -c '[[ $XDG_DATA_HOME == "$HOME/Games/Example Game/data" && $# == 0 ]]'
cp examples/native-qt.conf "$file"
"$w" /bin/bash -c '[[ $QT_QPA_PLATFORM == wayland && $1 == "keep me" ]]' demo "keep me"
cp examples/native-unity.conf "$file"
[[ $("$w" printf '<%s>' "keep me") == '<keep me><-force-wayland><-force-vulkan>' ]]
echo '[PASS] Seven example profiles' >&3
printf 'cwd=%s\n' "$w" > "$file"
if "$w" --dry-run true 2>"$root/error"; then exit 1; fi
grep -F "Did you mean cwd=$HOME/.local/bin?" "$root/error"
# Leave HOME expansion to the profile parser.
# shellcheck disable=SC2016
printf '%s\n' 'env.XDG_DATA_HOME=$HOME/data' 'args=--fullscreen' > "$file"
(cd "$HOME/Game Folder" && "$w" ./demo)
mkdir -p "$root/previous"
cp swell "$root/previous/launcher"
ln -sf "$root/previous/launcher" "$w"
printf 'args=old\n' > "$root/previous/$SteamAppId.conf"
printf 'args=imported\n' > "$root/previous/123.conf"
bash install.sh --import "$root/previous"
[[ ! -L $w && -x $w ]]
cmp "$HOME/.config/swell/123.conf" "$root/previous/123.conf"
grep -Fx 'args=--fullscreen' "$file"
"$w" --version
"$w" --debug true
log="$HOME/.cache/swell-$SteamAppId.log"
test -s "$log"
[[ $(stat -c %a "$log") == 600 ]]
mv "$log" "$root/saved-log"
ln -s "$root/saved-log" "$log"
if "$w" --debug true; then exit 1; fi
[[ -L $log && -s $root/saved-log ]]

unset SteamAppId SteamGameId
front=VK_LAYER_GE_wayland_steam_overlay_front_64
mid=VK_LAYER_GE_steam_overlay_component_64
back=VK_LAYER_GE_wayland_steam_overlay_back_64
actual=$(VK_INSTANCE_LAYERS="OTHER:$front:$mid:$back:VK_LAYER_VALVE_steam_overlay_64" "$w" printenv VK_INSTANCE_LAYERS)
[[ $actual == "$front:$mid:$back:OTHER" ]]
[[ $("$w" --version) == 'SWeLL 0.6.0-beta.3' ]]
[[ $("$w" --sdl printenv SDL_VIDEO_DRIVER) == wayland ]]
[[ $(SteamGameId=123 "$w" printf '%s') == imported ]]
if "$w" --diagnose invalid; then exit 1; fi
"$w" --help >"$root/help"
for option in --self-test --completion --doctor --bridge-info --remove-bridge --create-profile --rename-profile --list-profiles; do
    grep -Fq -- "$option" "$root/help"
done
if "$w" --completion bad || "$w" --self-test unexpected; then exit 1; fi
before=$(sha256sum "$HOME/.config/swell/123.conf")
env SteamAppId=123 XDG_CONFIG_HOME="$HOME/.config" "$w" --self-test
[[ $before == "$(sha256sum "$HOME/.config/swell/123.conf")" ]]
echo '[PASS] Installed self-test and grouped help' >&3
"$w" --doctor --help | grep -q -- --report
"$w" --bridge-info | grep -F "Installation: absent"
"$w" --check-updates | grep -F "Recommended revision"
if "$w" --dry-run --remove-bridge --yes; then exit 1; fi
bash uninstall.sh
[[ ! -e $HOME/.local/lib/swell/bridge.py ]]
[[ ! -e $HOME/.local/lib/swell/doctor.py ]]
[[ ! -e $HOME/.local/lib/swell/profiles.py ]]
[[ ! -e $w && -s $file ]]
printf 'unrelated\n' > "$w"
if bash install.sh || bash uninstall.sh; then exit 1; fi
grep -qx unrelated "$w"
echo '[PASS] Wrapper, installation and profiles' >&3
python3 -B tests/bridge.py
echo '[PASS] Bridge installer, pinned revisions and lifecycle' >&3
python3 -B tests/packages.py
echo "[PASS] Distribution detection, package queries and build output" >&3
mkdir -p "$HOME/unrelated-config"
env XDG_CONFIG_HOME="$HOME/unrelated-config" python3 -B tests/doctor.py Doctor.test_unexpected_probe
python3 -IB tests/profiles.py
echo '[PASS] Named profiles, import and inventory' >&3
python3 -B tests/doctor.py
echo '[PASS] Doctor and report privacy' >&3
bash tests/shells.sh >&3
python3 -IB tests/history.py
echo "[PASS] Historical privacy checks and redaction" >&3
python3 -B tests/package.py
echo '[PASS] Release archive, version checks and isolated installation' >&3
echo 'Tests passed' >&3
