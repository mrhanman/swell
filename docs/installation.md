# Installation

SWeLL targets native Steam and 64-bit Vulkan games on x86-64 Linux. The bridge uses XWayland for the input proxy. Start Steam at least once so its overlay files are available. Run the commands from the repository root as your regular user.

## Arch and CachyOS

Run `bash install.sh --plan` first. This inspects files and build requirements without downloading, installing or writing profiles. The optional bridge setup requires Python 3.10 or newer. On a minimal system, install Python with `sudo pacman -S --needed python` first.

| Command | What happens |
| --- | --- |
| `bash install.sh` | Install the wrapper and doctor helper without building the bridge. Python 3.10+ is required only to run doctor in this mode. |
| `bash install.sh --with-bridge` | Reuse a verified bridge or build it using installed tools. |
| `bash install.sh --install-deps` | Include bridge setup and offer to install missing Arch packages through pacman. |
| `~/.local/bin/swell --check` | Check the five default paths after installation. |

Only the package transaction invokes sudo. Review pacman's prompt. The installer checks git, cmake, ninja, gcc, pkgconf, libx11, wayland and vulkan-icd-loader. It never refreshes the package database or runs a system upgrade. If a package is unavailable, resolve system package updates normally before retrying.

For other distributions install Git, CMake, Ninja, a C++20 toolchain, pkg-config, the X11 and Wayland development packages, wayland-scanner and the Vulkan loader. Use `--with-bridge`. Diagnostics use awk, GNU grep, xargs and Linux procfs. Flatpak Steam and 32-bit setup are outside this installer’s scope.

## What gets installed

The doctor helper lives at `~/.local/lib/swell/doctor.py`. The wrapper goes in `~/.local/bin/swell`. If Steam cannot find it, use `"$HOME/.local/bin/swell" %command%`. Existing recognized wrappers are backed up. Profiles stay in place. Add `--import /path/to/profiles` to copy trusted numeric profiles without replacing existing ones.

The bridge installer checks three manifests under `$XDG_DATA_HOME/vulkan/explicit_layer.d` (default data directory `~/.local/share`) and two libraries under `~/.local/lib/steam-overlay-wayland`. It checks layer names, referenced paths and x86-64 ELF headers, including Steam's layer. It cannot verify an overlay opens. If the files pass, it skips the package manager, network and build. Partial or inconsistent installations stop the installer. Inspect paths with `./swell --check` and back up conflicting files before repairing them. Do not delete working files to test installation.

On a fresh setup, CMake builds in a temporary folder. Only the two bridge libraries and three explicit manifests are copied. The implicit meta-layer, Steam binaries and 32-bit components are not installed. An existing implicit layer is left alone. If copying fails, the installer attempts to remove only the files it created. System packages remain installed.

## Sources and overrides

Building executes third-party code as your user. Default builds fetch these commits and check all four IDs before invoking CMake. If a pinned revision is unavailable, the build stops. No DXVK-NVAPI runtime is installed.

| Source | Tested revision |
| --- | --- |
| [Wayland bridge](https://github.com/nanomatters/ge-steam-overlay-wayland) | `829603f5ab8e491ba6c4a128694632fe92d07411` |
| [DXVK-NVAPI v0.9.3](https://github.com/jp7677/dxvk-nvapi/tree/v0.9.3/external) | `9c0f214cb66b543ed6604ef04c29fde98832dc77` |
| vkroots | `20733b938267dcac60f6ac105dbb757f9cc8df9c` |
| Vulkan-Headers | `e3b1eec08173d6b825cd3ac88c885a63b621504a` |

New builds write `~/.local/lib/steam-overlay-wayland/swell-sources.json`. It records build inputs, not a live inspection of the binaries. Local source overrides are labeled local. Existing bridges without this file are reused with unknown provenance. Use `bash install.sh --plan` to see the record. The installed toolchain and Steam client can still change independently.

For reviewed local sources set all three paths below. They must contain CMakeLists.txt, vkroots.h and vulkan/vulkan.h respectively.

```sh
env SWELL_BRIDGE_SOURCE=/path/to/bridge \
    VKROOTS_INCLUDE_DIR=/path/to/vkroots \
    VULKAN_HEADERS_INCLUDE_DIR=/path/to/Vulkan-Headers/include \
    bash install.sh --with-bridge
```

Alternatively set SWELL_BRIDGE_REF to an upstream branch, tag or full lowercase commit ID to override the default pin. Supply both header overrides together. Set STEAM_ROOT for a nonstandard client directory or STEAM_OVERLAY_LIBRARY to the absolute path to the 64-bit steamoverlayvulkanlayer.so. This is distinct from gameoverlayrenderer.so.

## Testing and removal

Run `bash tests/test.sh` for offline tests. The manual GitHub Actions workflow **Bridge build smoke test** downloads the upstream sources and builds in a temporary home with a placeholder library. It tests compilation and installation only. Test Shift+Tab and controller focus in a real game separately.

Restore the game's previous launch options before running `bash uninstall.sh`. It removes the recognized wrapper and its doctor helper. Profiles, backups, logs, packages and shared bridge components remain available.
