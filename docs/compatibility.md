# Compatibility notes

These are observations from one CachyOS desktop with KDE Plasma on Wayland, AMD RADV and native Steam. They cover earlier builds of this wrapper. Retest before marking a release verified.

| Game | Setup | Observed result |
| --- | --- | --- |
| FINAL FANTASY XIII via WhiteRecomp | Linux, original Steam entry, Debug & Profile Tools enabled | Overlay and Steam Input worked |
| Crimson Desert | Proton with Wayland and HDR enabled | Overlay and Steam Input worked after enabling the per-game overlay |
| reNut | Direct Linux AppImage launch | Overlay and automatic layout switching worked |
| reNut via Quiver 4.3.0 | Launch through Quiver shortcut | Renderer preload disappeared before gameplay. Both checks failed |

## WhiteRecomp

Review [the example](../examples/whiterecomp.conf) and copy it to the SWeLL profile directory as `292120.conf` only if you intend to replace the original launcher. Check the Quiver install path. Debug tools were required in the tested build. XRC_FRAME_TIME=0 hid its frame display. The preload path must contain no spaces.

## reNut

Use [the example](../examples/renut.conf) with your shortcut's own ID. Direct launch bypasses Quiver's launch-time cloud save synchronization. Verify your saves before switching launch methods.

## Coverage gaps

Testing is still needed on NVIDIA, other desktops, Flatpak Steam, and additional native Vulkan titles. The wrapper requests the 64-bit components only.
