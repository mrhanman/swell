# Troubleshooting

First try the game without SWeLL. Check that Steam still shows Stop, the game uses Vulkan and Wayland, the overlay is enabled in both settings pages, and Steam Input has a gamepad layout.

1. Run `swell --check` to check five default file paths. This cannot verify runtime loading.
2. Run `swell --identify` during gameplay. Use `swell --diagnose-app APPID` for a one-time snapshot of related processes or `swell --diagnose PID` for one process. Helpers can share the same ID. Children that lost the ID will be absent.
3. Compare the launcher and gameplay rows. PPID identifies the parent. A library mapping alone cannot establish the active window backend or overlay functionality.

| Observation | Next check |
| --- | --- |
| preload=no and renderer=no | Check whether an intermediate launcher removed Steam's LD_PRELOAD. Compare a direct launch if safe for saves. |
| requested=no and layerEnv=absent | The startup environment lacks VK_INSTANCE_LAYERS. Compare parent and child. |
| requested=yes but missing front, steam or back | Check manifest visibility inside the runtime. overridePath indicates VK_LAYER_PATH, which takes precedence over VK_ADD_LAYER_PATH. |
| All three loaded but no UI | Check renderer=yes, keyboard shortcut, focus, and the game's own overlay settings. |

For a detailed log use `swell --debug %command%` once. Look in `~/.cache/swell-APPID.log` or XDG_CACHE_HOME. Look for the GE front, Steam component and GE back in that order in the instance call stack. Check for surface translation and focus changes. Launchers may redirect child output elsewhere. Remove --debug afterwards.

Logs and dry runs can contain local paths, arguments and identifiers. Share only relevant redacted lines.
