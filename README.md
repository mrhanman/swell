# ![SWeLL — Native Wayland. Full Steam Ahead.](assets/brand/banner.svg)

**Steam Wayland Layer Loader** · 0.6.0-beta.3

[![Public beta](https://img.shields.io/badge/release-v0.6.0--beta.3-007d83)](https://github.com/mrhanman/swell/releases/tag/v0.6.0-beta.3)
[![Linux wrapper tests](https://github.com/mrhanman/swell/actions/workflows/test.yml/badge.svg?branch=main)](https://github.com/mrhanman/swell/actions/workflows/test.yml)
[![MIT license](https://img.shields.io/badge/license-MIT-2463a1)](LICENSE)
![Linux x86-64](https://img.shields.io/badge/Linux-x86--64-34475e)
[![Beta 3 archive downloads](https://img.shields.io/github/downloads/mrhanman/swell/v0.6.0-beta.3/swell-0.6.0-beta.3.tar.gz)](https://github.com/mrhanman/swell/releases)

If Shift+Tab does nothing or your controller stays in Desktop mode, SWeLL can help restore the Steam Overlay and Steam Input layouts in 64-bit Vulkan games on Wayland.

**[Download SWeLL 0.6.0-beta.3 for Linux](https://github.com/mrhanman/swell/releases/download/v0.6.0-beta.3/swell-0.6.0-beta.3.tar.gz)** · [SHA-256 checksum](https://github.com/mrhanman/swell/releases/download/v0.6.0-beta.3/swell-0.6.0-beta.3.tar.gz.sha256) · [Release notes](https://github.com/mrhanman/swell/releases/tag/v0.6.0-beta.3)

Save both files in the same folder, then [verify the download](#verify-a-download).

## Do I need SWeLL?

**If the overlay and your controller layout already work, keep your setup.** Try the game from Steam first. Check Shift+Tab and test a custom binding in gameplay. The Steam button can open the overlay even when keyboard shortcuts and rear buttons fail.

Consider SWeLL if a native Wayland game uses Vulkan and the overlay fails, the controller stays in Desktop mode or a game-specific binding is ignored. In testing, Azahar gained overlay access and layout switching in a single window. In RetroArch, SWeLL restored Shift+Tab and custom keyboard bindings with the SDL2 controller driver.

If the game uses XWayland, leave SWeLL out of its launch options. See [tested setups and limitations](docs/compatibility.md) before opting into native Wayland.

## Beta scope

Use native Steam on x86-64 Linux in a Wayland session with XWayland available. SWeLL is a Bash wrapper that loads the [GE Wayland overlay bridge](https://github.com/nanomatters/ge-steam-overlay-wayland) with Steam's overlay between its two Vulkan layers. The game stays on Wayland while the bridge uses an X11 proxy for input.

Beta 2 restored the overlay and Steam Controller layouts in WhiteRecomp, reNut and Crimson Desert on one CachyOS desktop with KDE Plasma and AMD RADV.

The installer builds the bridge from separately downloaded sources. It leaves Valve's libraries in place. See [compatibility notes](docs/compatibility.md) for known launcher limitations and tested configurations.

## Verify a download

Run these commands from the download folder.

```sh
sha256sum --check swell-0.6.0-beta.3.tar.gz.sha256 &&
    tar -xzf swell-0.6.0-beta.3.tar.gz &&
    cd swell-0.6.0-beta.3
```

If you cloned the repository, start from its root instead.

## Try it with one game

1. Run `bash install.sh --plan`. On Arch, CachyOS, Debian, Ubuntu, Fedora or openSUSE with native Steam, use `bash install.sh --install-deps` to install missing build packages and set up the 64-bit bridge. See [installation](docs/installation.md) for experimental distro coverage and manual setup. Verify with `~/.local/bin/swell --check`.
2. In Steam, enable the overlay globally and in the game's properties. Save your current launch options.
3. For a game with empty launch options, enter `swell %command%`. If you already have options, [keep your arguments](docs/configuration.md).
4. During gameplay, try Shift+Tab and the controller's Steam button. Check that your game layout activates. Remove the wrapper from Launch Options to undo the change.

No additional launcher or profile is required. See [example profiles](examples/README.md) for optional per-game settings. The game must already support Wayland and Vulkan. SWeLL does not install a compositor, replace Steam, or supply Valve's libraries.

| I want to… | Start here |
| --- | --- |
| Find a shortcut ID or change the launch command | [Profiles and arguments](docs/configuration.md) |
| See the setups tested so far | [Compatibility notes](docs/compatibility.md) |
| Adopt, update or restore a bridge | [Bridge management](docs/installation.md#bridge-management) |
| Diagnose a missing overlay | [Troubleshooting](docs/troubleshooting.md) |
| Contribute or share a result | [Contributing](CONTRIBUTING.md) |

## Shell completions

Run the line for your shell after installation. For persistent completions, put the same line in the indicated startup file. Skip this step if you only use SWeLL through Steam. The installer leaves shell configuration untouched.

| Shell | Command | Startup file |
| --- | --- | --- |
| Fish | `swell --completion fish \| source` | `~/.config/fish/config.fish` |
| Bash | `source <(swell --completion bash)` | `~/.bashrc` |
| Zsh | `source <(swell --completion zsh)` | `~/.zshrc` after `compinit` |

Ensure `swell` is on your shell's PATH first. For Zsh without completion initialization, run `autoload -Uz compinit && compinit` once per session before sourcing. Try typing `swell --doctor --` and pressing Tab. Remove the startup line when uninstalling.

## Check your setup

Start with `swell --help` and `swell --self-test`. The self-test runs the wrapper against a temporary profile and simple system commands. It leaves your games, profiles and bridge alone. It cannot confirm overlay visibility.

Profiles can use `APPID.conf` or `Game Name - APPID.conf`. Keep one file per ID. Run `swell --list-profiles` for a local inventory with validation results. The listing includes game names and IDs. See [profile discovery](docs/configuration.md#find-a-profile) for naming and duplicate handling.

With the game running, find its PID using `swell --identify`. Use `swell --create-profile 4242` for a numeric filename or `swell --create-profile 4242 --name "Example Game"` for a named one. Rename an existing profile with `swell --rename-profile 123 "Example Game"` or restore `123.conf` with `swell --rename-profile 123 --numeric`. Replace the example PID and AppID with your own. Put `--dry-run` before either management command to preview it.

Run `swell --doctor` for a local check. It names failing profiles locally and uses anonymous labels with `--report`. For a running game, look up its ID with `swell --identify` and run `swell --doctor --app APPID`. See [diagnostic reports](docs/troubleshooting.md#doctor) before sharing output. Doctor, profile listing and renaming need Python 3.10+. Launch, identification and creation work without Python. See [filesystem requirements](docs/installation.md#profile-filesystem-requirements) for creation and renaming.

## Reporting results

Compare the same scene with and without the wrapper. Include the launcher, graphics driver, desktop, game version and whether Shift+Tab, the Steam button and the controller layout worked during gameplay. Review any report before posting. Keep full logs, personal paths and account identifiers private.

## Credits and licensing

SWeLL uses the separately installed [nanomatters bridge](https://github.com/nanomatters/ge-steam-overlay-wayland), a fork of [DekoDX's project](https://github.com/DekoDX/ge-steam-overlay-wayland) derived from work in Proton-GE. See the [upstream license notice](https://github.com/nanomatters/ge-steam-overlay-wayland/blob/main/LICENSE). This repository contains no bridge or Steam binaries. SWeLL is an independent project. SWeLL is released under the [MIT License](LICENSE).

The installer also fetches [DXVK-NVAPI](https://github.com/jp7677/dxvk-nvapi) for the [vkroots](https://github.com/misyltoad/vkroots) and [Vulkan-Headers](https://github.com/KhronosGroup/Vulkan-Headers) build inputs. See [source revisions](docs/installation.md#sources-and-overrides). Upstream components retain their separate license notices. The artwork uses outlined [Montserrat](https://github.com/JulietaUla/Montserrat) lettering for the tagline.
