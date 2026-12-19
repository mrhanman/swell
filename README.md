# ![SWeLL — Native Wayland. Full Steam Ahead.](assets/brand/banner.svg)

**Steam Wayland Layer Loader** · 0.5.2

SWeLL is a Bash wrapper for Steam games that use Vulkan on Wayland. It requests the [GE Wayland overlay bridge](https://github.com/nanomatters/ge-steam-overlay-wayland) in the order needed to put Steam's overlay between the two bridge layers. This can restore Shift+Tab and help Steam Input select the game's controller layout.

## Verify a download

Download the matching `.tar.gz` and `.tar.gz.sha256` release assets into one folder. From that folder, verify the archive before extracting it.

```sh
sha256sum --check swell-0.5.2.tar.gz.sha256 &&
    tar -xzf swell-0.5.2.tar.gz &&
    cd swell-0.5.2
```

If you cloned the repository, start from its root instead.

## Try it with one game

1. Run `bash install.sh --plan`. On Arch, CachyOS, Debian, Ubuntu, Fedora or openSUSE with native Steam, use `bash install.sh --install-deps` to install missing build packages and set up the 64-bit bridge. See [installation](docs/installation.md) for experimental distro coverage and manual setup. Verify with `~/.local/bin/swell --check`.
2. In Steam, enable the overlay globally and in the game's properties. Save your current launch options.
3. For a game with empty launch options, enter `swell %command%`. If you already have options, [keep your arguments](docs/configuration.md).
4. During gameplay, try Shift+Tab and the controller's Steam button. Check that your game layout activates. Remove the wrapper from Launch Options to undo the change.

No profile is required for the common case. The game must already support Wayland and Vulkan. SWeLL does not install a compositor, replace Steam, or supply Valve's libraries.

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

Run `swell --doctor` for a local check. For a running game, look up its ID with `swell --identify` and run `swell --doctor --app APPID`. See [diagnostic reports](docs/troubleshooting.md#doctor) before sharing output. Doctor needs Python 3.10+. Launching games still uses Bash.

## Credits and licensing

SWeLL uses the separately installed [nanomatters bridge](https://github.com/nanomatters/ge-steam-overlay-wayland), a fork of [DekoDX's project](https://github.com/DekoDX/ge-steam-overlay-wayland) derived from work in Proton-GE. See the [upstream license notice](https://github.com/nanomatters/ge-steam-overlay-wayland/blob/main/LICENSE). This repository contains no bridge or Steam binaries. SWeLL is an independent project. SWeLL is released under the [MIT License](LICENSE).
