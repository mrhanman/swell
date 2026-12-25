# Configuring a game

Replace the single Steam placeholder in your launch options with `swell %command%`. For example, `PROTON_ENABLE_WAYLAND=1 %command% -fullscreen` becomes `PROTON_ENABLE_WAYLAND=1 swell %command% -fullscreen`. Keep arguments after the placeholder. SWeLL preserves unrelated explicit layers after its three bridge entries.

See the [example profiles](../examples/README.md) for optional per-game settings. The example folders are placeholders. No third-party launcher is required.

## Find a profile

Launch through Steam, then run `swell --identify`. Choose the game PID and run `swell --create-profile PID` while it is open. The new file contains commented suggestions. Review temporary mounts and launcher paths before enabling any setting. Existing files are protected.

Profiles live in `~/.config/swell/APPID.conf` or `$XDG_CONFIG_HOME/swell/`. The filename uses SteamAppId, falling back to SteamGameId when empty. A nonempty invalid SteamAppId disables profile selection even if SteamGameId is valid. Non-Steam shortcut IDs can differ between machines.

Use positive ASCII decimal IDs without leading zeros. SWeLL treats IDs as strings, so large shortcut IDs work without an integer size limit. Earlier versions could launch with `0.conf` or `00123.conf`. These files may still be imported, but SWeLL ignores them and doctor warns about them. Check the actual ID with `swell --identify` before renaming a file. Preserve any existing destination profile.

A missing profile leaves Steam's command intact. An existing profile must open as a readable regular file. Check permissions and symlink targets if launch stops. Use `--no-profile` to bypass the profile explicitly.

## Multiple arguments

Each `args=` line adds **one** argument. For example, on a supported Unity build, the following profile with `swell %command%` in Steam is equivalent to `swell %command% -force-wayland -force-vulkan` with no profile.

```ini
args=-force-wayland
args=-force-vulkan
```

Writing `args=-force-wayland -force-vulkan` passes one argument containing a space. Unity can ignore it and start on X11. Keep spaces within a single value such as `args=My Saved Game`. The dry run displays escaped spaces inside a single argument.

## Syntax

One setting per line. Start comments with # in column one. Use no shell quotes or inline comments. Only use trusted profiles because they can replace the executable and preload libraries.

| Directive | Effect |
| --- | --- |
| `sdl=wayland` | Requests Wayland for SDL 2 and 3 |
| `cwd=~/Games/Demo` | Changes to an existing directory |
| `exec=./demo` | Replaces Steam's whole command and its arguments |
| `args=--fullscreen` | Appends one literal argument per line, preserving spaces |
| `env.NAME=value` | Sets a child environment variable |
| `unset=NAME` | Removes a child environment variable |

Relative executables such as `./demo` resolve from `cwd=` when set, or from the launch directory (usually Steam's Start In). Launch and ordinary dry runs require an executable file in that context.

Paths in cwd, exec and env values support leading `~/`, `$HOME/`, `$DATA/` and `$STEAM/`. DATA uses XDG_DATA_HOME or ~/.local/share. STEAM uses STEAM_ROOT or ~/.local/share/Steam. Arguments are always literal. A custom XDG_DATA_HOME can hide manifests. SWeLL adds the original explicit directory when present unless VK_LAYER_PATH overrides discovery.

SWeLL applies `env.` and `unset` lines in file order after the Vulkan and SDL defaults. The last directive for each name wins. For example, `env.SDL_VIDEO_DRIVER=` sets an empty value, while `unset=SDL_VIDEO_DRIVER` removes the variable. These directives affect only the child environment. An explicit `VK_INSTANCE_LAYERS` assignment replaces the entire default list. Manifest discovery uses the resulting data and layer paths.

Dry runs show the SDL request separately from the effective SDL drivers and Vulkan layers. `<unset>` means absent, `<empty>` means present but empty, and `<set>` hides values outside the recognized driver names or Vulkan layer list format. Command arguments and local paths remain visible. Avoid storing secrets in profiles because environment assignments can briefly appear in the argument list of GNU `env`.

Preview without launching using `env SteamAppId=123 swell --dry-run /path/to/game`. Replace 123 and the command. Use `swell --no-profile %command%` to test the bridge alone, or `swell --sdl %command%` for a game that supports SDL Wayland.
