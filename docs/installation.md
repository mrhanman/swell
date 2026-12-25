# Installation

SWeLL targets native Steam and 64-bit Vulkan games on x86-64 Linux. The bridge uses XWayland for the input proxy. Start Steam at least once so its overlay files are available. Run the commands from the repository root as your regular user.

## First installation

Use Python 3.10 or newer as `python3` for bridge setup, diagnostics, profile listing and renaming. Install Python through your distribution first if needed. Launching a game with the wrapper needs only Bash and the usual Linux utilities.

1. Run `bash install.sh --plan` to see what would be installed. This reads the local package database without downloading, writing profiles or invoking sudo.
2. Run `bash install.sh --install-deps` to offer missing packages and build the pinned bridge. Review the package command and any prompts. Only the package transaction uses sudo. SWeLL does not request automatic confirmation or a system upgrade. The package manager may refresh its own metadata.
3. Run `~/.local/bin/swell --doctor`. Follow the launch options printed by the installer and test the overlay in a game.

### Package support

| System | Package tool | Build packages |
| --- | --- | --- |
| Arch, CachyOS | pacman | `git cmake ninja gcc pkgconf libx11 wayland vulkan-icd-loader` |
| Debian, Ubuntu | apt-get | `git cmake ninja-build gcc g++ pkg-config libx11-dev libwayland-dev libwayland-bin libvulkan-dev` |
| Fedora | dnf | `git-core cmake ninja-build gcc gcc-c++ pkgconf-pkg-config libX11-devel wayland-devel vulkan-loader-devel` |
| openSUSE Tumbleweed, Leap | zypper | `git-core cmake ninja gcc gcc-c++ pkgconf-pkg-config libX11-devel wayland-devel vulkan-devel` |

The non-Arch package lists are experimental. Available package names, compiler versions and Python versions vary by release. Use a conventional writable installation. Automatic setup skips detected OSTree boots and systems with transactional-update. Other Arch derivatives advertising Arch compatibility can use pacman when available.

If a package is unavailable, review your system repositories. For manually provisioned systems use `bash install.sh --with-bridge` after installing Git, CMake, Ninja, C and C++20 compilers, pkg-config, X11 and Wayland development files, wayland-scanner and the Vulkan loader. Diagnostics use awk, GNU grep, xargs and Linux procfs. Install vulkan-tools for the optional vulkaninfo check. Flatpak Steam and 32-bit setup are outside this installer’s scope.

### Other options

| Command | What happens |
| --- | --- |
| `bash install.sh` | Install the wrapper and both helpers. Leave any bridge untouched. |
| `bash install.sh --with-bridge` | Reuse a verified bridge or build with existing tools. Skip package queries. |
| `bash install.sh --install-deps --verbose` | Include full Git and CMake output. Package prompts remain visible in both modes. |
| `swell --update-bridge --verbose` | Show the full build log when updating. |
| `~/.local/bin/swell --check` | Check the five default bridge paths. |

A verified existing bridge skips package setup and compilation even with `--install-deps`. The normal build displays progress and the last 16 KiB of a failing command’s output. Review verbose logs for personal information before sharing them.

## What gets installed

The helpers live in `~/.local/lib/swell/` (`doctor.py`, `profiles.py` and `bridge.py`). The wrapper goes in `~/.local/bin/swell`. If Steam cannot find it, use `"$HOME/.local/bin/swell" %command%`. Existing recognized wrappers are backed up. Profiles stay in place. Add `--import /path/to/profiles` to copy trusted numeric or [named profiles](configuration.md#find-a-profile). The wrapper installer and import work without Python.

Import preserves filenames, including legacy numeric names, and never replaces a destination profile for the same ID. It skips duplicate source IDs as a group, symlink sources and nonregular files. An existing dangling link reserves its ID. A matching suffix can be imported even when the descriptive name is unsafe. Review `swell --list-profiles` after import and correct any unsafe names before launching.

The bridge installer checks three manifests under `$XDG_DATA_HOME/vulkan/explicit_layer.d` (default data directory `~/.local/share`) and two libraries under `~/.local/lib/steam-overlay-wayland`. It checks layer names, referenced paths and x86-64 ELF headers, including Steam's layer. It cannot verify an overlay opens. If the files pass, it skips the package manager, network and build. Partial or inconsistent installations stop the installer. Inspect paths with `./swell --check` and back up conflicting files before repairing them. Do not delete working files to test installation.

On a fresh setup, CMake builds in a temporary folder. Only the two bridge libraries and three explicit manifests are copied. The implicit meta-layer, Steam binaries and 32-bit components are not installed. An existing implicit layer is left alone. If copying fails, the installer attempts to remove only the files it created. System packages remain installed.

### Profile filesystem requirements

Creation and installer import stage a private file in the profile directory and publish the complete file with `ln -T`. Both require hard links and fail safely on filesystems that lack them, such as FAT and exFAT. Creation uses `getconf NAME_MAX` to check filename length. Creation, identification and import work without Python. An interruption can leave a hidden staging file (`.create.*` or `.import.*`), which discovery ignores.

Renaming uses Python 3.10+ with standard-library `ctypes` and Linux `renameat2(RENAME_NOREPLACE)`. The C library, kernel and filesystem must support this operation. SWeLL refuses unsupported moves without falling back to copying or overwriting. Listing and doctor do not require `ctypes`.

On supporting local filesystems, a rename changes the directory entry atomically. An interruption may occur after success but before confirmation. Check `swell --list-profiles` before retrying, especially on network mounts. Atomic renaming does not guarantee durability after power loss.

Creation and renaming protect the exact destination even if it appears after lookup. Another writer can still create a different filename for the same AppID after the final scan. Renaming rechecks the source inode, but a writer could replace the source between that check and the syscall. Use a trusted profile directory and avoid simultaneous changes. Resolve duplicates before launching.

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

From a source checkout, run `bash tests/test.sh` for offline tests. The installation archive omits development tools and tests. The manual **Distribution build checks** workflow resolves packages in Debian, Ubuntu, Fedora and openSUSE Tumbleweed containers, then compiles as a regular user. Only these disposable test containers install packages noninteractively. The manual GitHub Actions workflow **Bridge build smoke test** downloads the upstream sources and builds in a temporary home with a placeholder library. It tests compilation and installation only. Test Shift+Tab and controller focus in a real game separately.

Restore the game's previous launch options before running `bash uninstall.sh`. It removes the recognized wrapper and both helpers. Profiles, backups, logs, packages and shared bridge components remain available.
