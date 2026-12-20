# Compatibility notes

## Distribution builds

| Environment | Evidence | Remaining checks |
| --- | --- | --- |
| CachyOS | Local installation, update, rollback and gameplay on one desktop | Wider hardware coverage |
| Debian 13, Ubuntu 24.04, Fedora 43, openSUSE Tumbleweed | v0.5.0 container builds passed using a placeholder Steam library | Live Steam, overlay and controller focus |
| Arch Linux, openSUSE Leap | Installer package mappings | Fresh distro builds and gameplay |

Containers test package resolution and compilation. They do not exercise the desktop session or the interactive package transaction. Flatpak Steam and 32-bit bridge installation are outside current installer support.

## Where SWeLL helped

These observations come from one CachyOS desktop with KDE Plasma on Wayland, AMD RADV and native Steam. They include earlier wrapper versions and Beta 2. Results depend on the application build, launcher and controller. Try the same game and layout with and without SWeLL before changing other settings.

| Application | Setup | Observed result |
| --- | --- | --- |
| Azahar | Vulkan, one window, default Wayland via Steam | Adding `swell %command%` restored the overlay and Steam Input. Two separate windows triggered a Wayland protocol error even outside Steam. |
| RetroArch | Vulkan, Wayland input, SDL2 controller driver | The Steam button already worked. SWeLL restored Shift+Tab and rear buttons bound to keyboard keys across core switches. The udev controller driver still failed in this test. |
| reNut | Direct Linux AppImage shortcut | Overlay and automatic layout switching worked with SWeLL. An intermediate launcher dropped the renderer preload in a separate test. |
| WhiteRecomp | Original FINAL FANTASY XIII entry, Debug & Profile Tools enabled | Overlay and Steam Input worked. See setup below. |
| RPCS3 | Vulkan, native Wayland | Shift+Tab worked with SWeLL. After editing the layout in Big Picture, the overlay and a rear button mapped to F9 worked. RPCS3 still did not detect gyro or rear buttons directly. The layout change complicates attribution. |

## Optional Wayland setups

If the default setup works, keep it. For users who want native Wayland, first verify gameplay with the same flags without SWeLL.

| Application | Tested Steam launch options | Observed result |
| --- | --- | --- |
| Valheim | `swell %command% -force-wayland -force-vulkan` | Default XWayland worked without changes. On native Wayland the Steam button worked, but Shift+Tab and custom bindings needed SWeLL. Both flags also worked as [separate profile entries](../examples/native-unity.conf). |
| Eden | `QT_QPA_PLATFORM=wayland swell %command%` | On Wayland, SWeLL restored Shift+Tab and controller editing. With the default X11 backend, using SWeLL failed. See the [Qt profile](../examples/native-qt.conf). |
| Crimson Desert | Proton with Wayland and HDR enabled | Overlay and Steam Input worked with SWeLL after enabling the per-game overlay. The test did not establish whether SWeLL was required. |

## Known limitations

- **PCSX2** — The tested pcsx2-git package had file capabilities and ran with `AT_SECURE=1`. Steam's renderer and bridge layers were absent. A separate unprivileged copy of the same executable with accessible resources worked with SWeLL. Leave package permissions intact.
- **Dolphin** — The tested build used XWayland. Forcing native Wayland let the UI open but Vulkan surface creation failed when loading a game. Native Wayland overlay support remains unverified.

## WhiteRecomp

Review [the example](../examples/whiterecomp.conf) and copy it to the SWeLL profile directory as `292120.conf` only if you intend to replace the original launcher. Use the directory containing your own WhiteRecomp executable. Debug tools were required in the tested build. XRC_FRAME_TIME=0 hid its frame display. The preload path must contain no spaces.

## reNut

Use [the example](../examples/renut.conf) with your shortcut's own ID. Direct launch may bypass launcher-managed cloud save synchronization. Verify your saves before switching launch methods.

## Coverage gaps

Testing is still needed on NVIDIA, other desktops and additional native Vulkan titles. The wrapper requests the 64-bit components only.
