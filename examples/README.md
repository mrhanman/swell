# Example game profiles

Test the application with its usual Steam launch options first. If it needs help on native Wayland, try `swell %command%`. No separate launcher or profile is required. Use an example only when a game needs extra settings.

| Profile | When to use it | What Steam launches |
| --- | --- | --- |
| [Native Qt](native-qt.conf) | Request Wayland for a compatible Qt application such as Eden | Original command |
| [Native Unity](native-unity.conf) | Request Wayland and Vulkan on supported Unity builds such as Valheim | Original command plus two arguments |
| [Native SDL](native-sdl.conf) | Request Wayland for an SDL game | Original command |
| [Proton Wayland](proton-wayland.conf) | Request Wayland on a compatible Proton build, optionally with HDR | Original Proton command |
| [Custom data folder](custom-data.conf) | Choose where a native application stores data and optionally append a subcommand | Original command |
| [WhiteRecomp](whiterecomp.conf) | [Launch the compiled game directly](../docs/compatibility.md#whiterecomp) through the FINAL FANTASY XIII entry | Replacement executable |
| [reNut](renut.conf) | Start an AppImage directly from a Steam shortcut | Replacement AppImage |

## Try one profile

1. Launch the game from Steam. Run `swell --identify` and find the profile filename and numeric ID. Non-Steam shortcut IDs are specific to your setup.
2. Close the game. In the SWeLL folder you downloaded, open the example and review every line. Change paths and executable names to match your installation. Use one setting per line without shell quotes, even for spaces.
3. Copy the file to `~/.config/swell/` using `APPID.conf` or `Game Name - APPID.conf`. If you set `XDG_CONFIG_HOME`, use its `swell/` subdirectory instead. If a profile already exists, edit it manually.

For example, from the project root in Fish, replace 123 with the actual ID. First use `swell --list-profiles` to check that no named profile uses the ID. The copy command protects only the exact numeric filename.

```fish
set appid 123
set cfg ~/.config/swell
if test -n "$XDG_CONFIG_HOME"
    set cfg "$XDG_CONFIG_HOME/swell"
end
mkdir -p "$cfg"
cp -n examples/native-sdl.conf "$cfg/$appid.conf"
env SteamAppId=$appid ./swell --dry-run /bin/true
```

The preview checks parsing and command selection. It skips applying environment changes and never starts the game. Test the result from Steam. To temporarily bypass a profile, use `swell --no-profile %command%`.

## Before replacing a command

The `exec=` directive replaces the entire Steam command, including Proton and any supplied arguments. Use it only for a native program you intend to launch directly. Set `cwd=` to its directory, then use a relative executable path such as `./game`. Add each required argument on a separate `args=` line.

Direct launches may skip a launcher's updates or cloud save synchronization. A custom data folder can make existing saves appear missing. Check save locations and make a backup before changing either behavior. None of these profiles moves save files.

See [profile syntax](../docs/configuration.md) and [tested setups](../docs/compatibility.md).
