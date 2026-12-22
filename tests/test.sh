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
"$w" --diagnose-app "$SteamAppId" | grep -F "PID $pid sleep"
"$w" --diagnose "$pid"
"$w" --dry-run echo original | grep 'Command: echo original'
mkdir -p "$HOME/Game Folder" "$HOME/.local/share/vulkan/explicit_layer.d"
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
printf '%s\n' 'args=a b' 'args=$(echo bad)' 'args=' > "$file"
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
for option in --self-test --completion --doctor --bridge-info --remove-bridge --create-profile; do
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
[[ ! -e $w && -s $file ]]
printf 'unrelated\n' > "$w"
if bash install.sh || bash uninstall.sh; then exit 1; fi
grep -qx unrelated "$w"
echo '[PASS] Wrapper, installation and profiles' >&3
python3 -B tests/bridge.py
echo '[PASS] Bridge installer, pinned revisions and lifecycle' >&3
python3 -B tests/packages.py
echo "[PASS] Distribution detection, package queries and build output" >&3
python3 -B tests/doctor.py
echo '[PASS] Doctor and report privacy' >&3
bash tests/shells.sh >&3
python3 -IB tests/history.py
echo "[PASS] Historical privacy checks and redaction" >&3
python3 -B tests/package.py
echo '[PASS] Release archive, version checks and isolated installation' >&3
echo 'Tests passed' >&3
