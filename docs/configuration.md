# Configuring a game

Replace the single Steam placeholder in your launch options with `swell %command%`. For example, `PROTON_ENABLE_WAYLAND=1 %command% -fullscreen` becomes `PROTON_ENABLE_WAYLAND=1 swell %command% -fullscreen`. Keep arguments after the placeholder. SWeLL preserves unrelated explicit layers after its three bridge entries.

See the [example profiles](../examples/README.md) for optional per-game settings. The example folders are placeholders. No third-party launcher is required.

## Find a profile

Launch through Steam, then run `swell --identify`. It shows the matching filename or suggests a numeric filename when no profile exists. Choose the game PID and run `swell --create-profile PID` while it is open. This creates a numeric profile only if the ID is unused. Add `--name "Example Game"` to choose a descriptive name instead. The new file contains commented suggestions. Review temporary mounts and launcher paths before enabling any setting. Existing files are protected.

Profiles live in `~/.config/swell/` or `$XDG_CONFIG_HOME/swell/`. Choose **one** filename per game. For example, `892970.conf` and `Valheim - 892970.conf` both select the same game. You can rename an existing file in your file manager without changing its contents. Check for conflicts first. Older wrappers recognize only numeric filenames.

The final literal ` - APPID.conf` suffix determines the ID. Use a single space on each side of the separator and lowercase `.conf`. Names may contain spaces, Unicode, hyphens and literal shell punctuation. For example, `Example - Deluxe - 123.conf` selects ID `123`. A descriptive name must be nonempty UTF-8, with no leading dot, leading or trailing whitespace, control characters or bidirectional formatting controls. A slash cannot occur within a Linux filename.

SWeLL uses SteamAppId, falling back to SteamGameId when empty. A nonempty invalid SteamAppId disables profile selection even if SteamGameId is valid. Non-Steam shortcut IDs can differ between machines.

Use positive ASCII decimal IDs without leading zeros. SWeLL treats IDs as strings, so large shortcut IDs work without an integer size limit. Earlier versions could launch with `0.conf` or `00123.conf`. These files may still be imported, but SWeLL ignores them and doctor warns about them. Check the actual ID with `swell --identify` before renaming a file. Preserve any existing destination profile.

Run `swell --list-profiles` to see each AppID, descriptive name and validation status. A dash marks a numeric profile. Ignored filenames appear as warnings. A failure makes the command exit unsuccessfully. This local listing reveals game names and IDs. Use [doctor reports](troubleshooting.md#doctor) for sharing.

SWeLL checks the numeric path and scans the directory for matching suffixes. It needs read and search permission on the profile directory. Duplicate IDs block launch for that game, even if one match is hidden, unsafe or a broken link. A single unsafe name also blocks launch. Move extra files outside the directory and give the remaining file a safe name. Installation and launch never rename profiles.

A missing profile leaves Steam's command intact. An existing profile must open as a readable regular file. Check permissions and symlink targets if launch stops. Use `--no-profile` to bypass the profile explicitly.

### Create and rename profiles

In these examples, replace the running game's PID `4242` and the profile AppID `123` with your own. Choose one creation command per game. SWeLL takes the ID from the running process. You supply the name.

```sh
swell --create-profile 4242
swell --create-profile 4242 --name "Example Game"
swell --dry-run --create-profile 4242 --name "Example Game"
```

Rename an existing profile by ID even when the game is closed. The same command changes an existing description or adds one to a numeric profile. Use `--numeric` to return to `123.conf`.

```sh
swell --rename-profile 123 "Example Game"
swell --dry-run --rename-profile 123 "Example Game - Deluxe"
swell --dry-run --rename-profile 123 --numeric
swell --rename-profile 123 --numeric
```

Quote shell punctuation literally. For a name beginning with a hyphen, supply a separate `--` before the name, even when quoting it.

```sh
swell --create-profile 4242 --name -- "-Example"
swell --rename-profile 123 -- "--numeric"
```

Use a single `--dry-run` before the management command, without launch flags. Previews show escaped local paths and check permissions and names without creating directories or files. Filesystem support and later collisions can still affect the actual operation. The filename limit counts UTF-8 bytes, including the full suffix and ID. Shorten the description if it exceeds the limit.

Renaming requires one regular profile with a safe filename. Symbolic links and nonregular entries are refused, even for an unchanged name. An identical filename succeeds without modifying the file. SWeLL leaves the contents, permissions, owner and inode intact. It does not read directives or test the game, so a broken or unreadable profile can be renamed when directory permissions allow. See [filesystem requirements and concurrency](installation.md#profile-filesystem-requirements).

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
