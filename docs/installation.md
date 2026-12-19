# Installation

Use a regular Linux user account. The tested setup uses the native Steam package, a Wayland session with XWayland available for the proxy, and a 64-bit Vulkan game. The scripts use Bash, GNU coreutils, grep, awk, xargs and Linux procfs.

## Bridge

Follow the [upstream build instructions](https://github.com/nanomatters/ge-steam-overlay-wayland#build). The bridge must find the Steam Vulkan overlay library at build time. For the layout checked by SWeLL, install the two 64-bit bridge libraries under `~/.local/lib/steam-overlay-wayland/` and the three explicit manifests under `~/.local/share/vulkan/explicit_layer.d/`. A custom data home changes the manifest location. The installer manages only the wrapper.

## Wrapper

From the repository root, run

```sh
bash install.sh
~/.local/bin/swell --version
~/.local/bin/swell --check
```

An existing recognized wrapper is backed up. Profiles in the existing SWeLL config directory stay in place. To copy numeric profiles from a trusted directory, run `bash install.sh --import /path/to/profiles`. Existing profiles win. The installer leaves the examples alone.

If Steam cannot find the command, use `"$HOME/.local/bin/swell" %command%`. Restart Steam after changing its environment.

## Remove

Restore each game's previous launch options first. Run `bash uninstall.sh` from the checkout. Profiles, logs, backups and upstream components remain available.
