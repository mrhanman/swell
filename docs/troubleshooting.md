# Troubleshooting

Start with `swell --self-test` to exercise argument handling, profile isolation, SDL variables and Vulkan layer ordering. If that fails, reinstall the wrapper with `bash install.sh` from the extracted distribution and retry. A passing self-test still leaves system and game behavior to check.

Try the game without SWeLL. Check that Steam still shows Stop, the game uses Vulkan and Wayland, the overlay is enabled in both settings pages, and Steam Input has a gamepad layout.

1. Run `swell --check` to check five default file paths. This cannot verify runtime loading.
2. Run `swell --identify` during gameplay. Use `swell --diagnose-app APPID` for a one-time snapshot of related processes or `swell --diagnose PID` for one process. Helpers can share the same ID. Children that lost the ID will be absent.
3. Compare the launcher and gameplay rows. PPID identifies the parent. A library mapping alone cannot establish the active window backend or overlay functionality.

| Observation | Next check |
| --- | --- |
| preload=no and renderer=no | Check whether an intermediate launcher removed Steam's LD_PRELOAD. Compare a direct launch if safe for saves. |
| requested=no and layerEnv=absent | The startup environment lacks VK_INSTANCE_LAYERS. Compare parent and child. |
| requested=yes but missing front, steam or back | Check manifest visibility inside the runtime. overridePath indicates VK_LAYER_PATH, which takes precedence over VK_ADD_LAYER_PATH. |
| Overlay sounds play but the image freezes or disappears | Compare launcher and game rows in `swell --diagnose-app APPID`. If both load all three layers, try direct launch where supported. See [WhiteRecomp](compatibility.md#whiterecomp). Multiple loaded stacks alone do not establish a conflict. |
| All three loaded but no UI | Check renderer=yes, keyboard shortcut, focus, and the game's own overlay settings. |

For a detailed log use `swell --debug %command%` once. Look in `~/.cache/swell-APPID.log` or XDG_CACHE_HOME. Look for the GE front, Steam component and GE back in that order in the instance call stack. Check for surface translation and focus changes. Launchers may redirect child output elsewhere. Remove --debug afterwards.

New debug logs are owner-only. SWeLL refuses a symlink at the log destination. Logs and dry runs can contain local paths, arguments and identifiers. Share only relevant redacted lines.

## Doctor

From the repository run `./swell --doctor` or use `swell --doctor` after installation. This is a one-time local check. It never launches a game, installs packages, uploads output or edits your profiles. The optional `vulkaninfo --summary` probe loads your system Vulkan stack for up to eight seconds. It describes the desktop session. A container or game may see different devices and layer paths.

| Command | When to use it |
| --- | --- |
| `swell --list-profiles` | Inspect individual local profile names, IDs and dry-run results |
| `swell --doctor` | Check desktop variables, tools, Steam, the explicit bridge and all profiles and flag invalid filenames |
| `swell --doctor --app 292120` | Check one profile and look for matching Vulkan processes while playing |
| `swell --doctor --verbose` | Include local paths, device details when available, and PIDs in app mode |
| `swell --doctor --app 292120 --report` | Print a Markdown report for review before posting |

Use your own shortcut ID from `swell --identify`. A launcher and a child can share that ID. If one Vulkan process has the renderer and all three layers mapped, doctor allows incomplete helper processes. Check that the game itself responds to Shift+Tab. A snapshot cannot prove which process owns a window. A missing Steam process, inactive game, or older installation without a source receipt can be normal.

If creation or renaming fails, check directory write and search permissions and [filesystem support](installation.md#profile-filesystem-requirements). Run `swell --list-profiles` before retrying. Use `swell --rename-profile 123 --numeric` for a single safe regular profile, replacing `123` with the AppID. Correct unsafe names and symbolic links manually after checking for collisions.

For duplicate IDs, check both `APPID.conf` and names ending in ` - APPID.conf`, including hidden files and dangling links. Move spare copies outside the profile folder. For an unsafe name, rename the file to the unused numeric filename or choose a [safe description](configuration.md#find-a-profile). If lookup fails, check that the directory is readable and searchable. Use `swell --no-profile %command%` to bypass discovery temporarily.

Doctor summarizes successful profile checks. Local output names each failing or ignored profile without requiring `--verbose`. For example, if `123.conf` fails its executable check, verify the file exists, has execute permission and resolves from the intended directory. An unresolved relative `exec=` without `cwd=` produces a warning because Steam may start elsewhere. This warning counts as neither a pass nor a failure. A missing absolute executable or a failed check with explicit `cwd=` is a failure.

Profiles are checked individually through `--dry-run` from the current directory. If relative paths depend on Steam's Start In setting, repeat the check there. Use `env SteamAppId=292120 swell --dry-run /bin/true` locally for the exact parser message. This can expose arguments.

The local inventory has no report mode. Doctor reports replace filenames with anonymous labels such as `Profile 1`, numbered in sorted order within the selected profiles. They use fixed labels, counts and broad platform details. They omit paths, user names, app IDs, PIDs, executable names, profile values, raw logs and detailed hardware names. Report mode suppresses verbose output and colors. Review before posting and do not append debug logs. Set NO_COLOR to disable terminal colors. Redirected output is plain.

Exit code 0 means no hard failures, including runs with warnings. Code 1 indicates a failed check and 2 means invalid options. Missing files are evaluated at SWeLL's standard paths. Review custom installations before attempting repair.

## Reading live process clues

Match the number on each window and execution row to the corresponding Vulkan process. A mapped Qt plugin is a clue. An X11 proxy or a launcher may coexist with a native Wayland game window. Check the game window in your compositor. For Unity, look for `The selected window backend` in the current Player.log. Loaded Vulkan extensions and client libraries alone cannot establish the active backend.

If input stops responding on X11, remove SWeLL and restore the original launch options. Verify normal controls before retrying. When moving launch flags to a profile, use [one argument per line](configuration.md#multiple-arguments).

Linux [secure execution](https://man7.org/linux/man-pages/man8/ld.so.8.html) can restrict Steam's renderer preload. Doctor checks AT_SECURE for readable matching processes. Unknown means the check was inconclusive. A restricted process may be absent entirely if its environment or mappings cannot be read. Keep protective permissions in place and run Steam and SWeLL as your regular user.
