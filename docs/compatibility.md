# Compatibility notes

## Distribution builds

| Environment | Evidence | Remaining checks |
| --- | --- | --- |
| CachyOS | Local installation, update, rollback and gameplay on one desktop | Wider hardware coverage |
| Debian 13, Ubuntu 24.04, Fedora 43, openSUSE Tumbleweed | v0.5.0 container builds passed using a placeholder Steam library | Live Steam, overlay and controller focus |
| Arch Linux, openSUSE Leap | Installer package mappings | Fresh distro builds and gameplay |

Containers test package resolution and compilation. They do not exercise the desktop session or the interactive package transaction. Flatpak Steam and 32-bit bridge installation are outside current installer support.

## Game observations

These are observations from one CachyOS desktop with KDE Plasma on Wayland, AMD RADV and native Steam. They cover earlier builds of this wrapper. Retest before marking a release verified.

| Game | Setup | Observed result |
| --- | --- | --- |
| FINAL FANTASY XIII via WhiteRecomp | Linux, original Steam entry, Debug & Profile Tools enabled | Overlay and Steam Input worked |
| Crimson Desert | Proton with Wayland and HDR enabled | Overlay and Steam Input worked after enabling the per-game overlay |
| reNut | Direct Linux AppImage launch | Overlay and automatic layout switching worked |
| reNut | Steam shortcut through a third-party launcher | Renderer preload disappeared before gameplay. Both checks failed |

## WhiteRecomp

Review [the example](../examples/whiterecomp.conf) and copy it to the SWeLL profile directory as `292120.conf` only if you intend to replace the original launcher. Use the directory containing your own WhiteRecomp executable. Debug tools were required in the tested build. XRC_FRAME_TIME=0 hid its frame display. The preload path must contain no spaces.

## reNut

Use [the example](../examples/renut.conf) with your shortcut's own ID. Direct launch may bypass launcher-managed cloud save synchronization. Verify your saves before switching launch methods.

## Coverage gaps

Testing is still needed on NVIDIA, other desktops and additional native Vulkan titles. The wrapper requests the 64-bit components only.
