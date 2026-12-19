# Installation

SWeLL targets native Steam and 64-bit Vulkan games on x86-64 Linux. The bridge uses XWayland for the input proxy. Start Steam at least once so its overlay files are available. Run the commands from the repository root as your regular user.

## Arch and CachyOS

Run `bash install.sh --plan` first. This inspects files and build requirements without downloading, installing or writing profiles. The optional bridge setup requires Python 3.10 or newer. On a minimal system, install Python with `sudo pacman -S --needed python` first.

| Command | What happens |
| --- | --- |
| `bash install.sh` | Install the wrapper and both helpers without building the bridge. Doctor and bridge management require Python 3.10+. |
| `bash install.sh --with-bridge` | Reuse a verified bridge or build it using installed tools. |
| `bash install.sh --install-deps` | Include bridge setup and offer to install missing Arch packages through pacman. |
| `~/.local/bin/swell --check` | Check the five default paths after installation. |

Only the package transaction invokes sudo. Review pacman's prompt. The installer checks git, cmake, ninja, gcc, pkgconf, libx11, wayland and vulkan-icd-loader. It never refreshes the package database or runs a system upgrade. If a package is unavailable, resolve system package updates normally before retrying.

For other distributions install Git, CMake, Ninja, a C++20 toolchain, pkg-config, the X11 and Wayland development packages, wayland-scanner and the Vulkan loader. Use `--with-bridge`. Diagnostics use awk, GNU grep, xargs and Linux procfs. Flatpak Steam and 32-bit setup are outside this installer’s scope.

## What gets installed

The helpers live in `~/.local/lib/swell/` (`doctor.py` and `bridge.py`). The wrapper goes in `~/.local/bin/swell`. If Steam cannot find it, use `"$HOME/.local/bin/swell" %command%`. Existing recognized wrappers are backed up. Profiles stay in place. Add `--import /path/to/profiles` to copy trusted numeric profiles without replacing existing ones.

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

## Bridge management

Run these commands as your regular user with the same XDG data directory you used to install the bridge. Game launches never trigger checks or downloads. Close games before changing the bridge.

| Command | Effect |
| --- | --- |
| `swell --bridge-info` | Verify files and display ownership, recorded revision, recommended pin and rollback target. |
| `swell --check-updates` | Compare recorded sources with this copy of SWeLL offline. A difference alone cannot establish which commit is newer. |
| `swell --adopt-bridge` | Write checksums into the source record. Keep all five active files and any recorded revisions. |
| `swell --update-bridge` | Build the bundled pins if the recorded inputs differ or are unknown. Requires the build tools above. |
| `swell --rollback-bridge` | Swap active and previous installations, or restore the removed build when no active files remain. |
| `swell --remove-bridge --yes` | Remove only an unchanged SWeLL build and its receipt. Keep a recovery copy. |

Append `--dry-run` to preview adoption, update, rollback or removal. Omit `--yes` for previews. Previews skip compilation. Add `--upstream` to a check or update to query the bridge's experimental main branch for that invocation. Each invocation resolves main separately. An upstream update executes third-party build code from that commit. Header pins stay fixed. Unset source and header overrides before updating.

### Existing installations

Older installs count as unmanaged until you adopt them. If the overlay already works, you can keep using it indefinitely without adoption. Only adopt files you trust. Checksums detect subsequent changes and cannot establish original provenance.

```sh
swell --bridge-info
swell --adopt-bridge --dry-run
swell --adopt-bridge
swell --check-updates
```

An unknown revision stays unknown. Adoption allows a later explicit update to replace the active files. Direct removal of the adopted copy is blocked. To return to that copy after the first update, run `swell --rollback-bridge`. Steam libraries, implicit manifests and profiles stay untouched.

Updates verify staged files, save the current installation, replace files individually and verify again. A caught replacement failure triggers a restore attempt. The five files span directories and cannot switch atomically as a group. If interrupted by power loss, preserve any `.swell-save-*` folder and inspect the files before attempting repairs. Backups live beside the libraries under `~/.local/lib/steam-overlay-wayland/`. The previous version uses `.swell-previous` and the last removed build uses `.swell-removed`. When an older adopted backup rotates out of the rollback slot, SWeLL prints the retained archive path. Keep a separate backup for long-term storage. A successful file check still needs an in-game overlay and controller test.

## Testing and removal

Run `bash tests/test.sh` for offline tests. The manual GitHub Actions workflow **Bridge build smoke test** downloads the upstream sources and builds in a temporary home with a placeholder library. It tests compilation and installation only. Test Shift+Tab and controller focus in a real game separately.

Restore the game's previous launch options before running `bash uninstall.sh`. It removes the recognized wrapper and both helpers. Profiles, backups, logs, packages and shared bridge components remain available.
