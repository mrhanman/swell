#!/bin/bash
set -eu
cd "$(dirname "$0")/.."
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
export HOME="$tmp" XDG_CONFIG_HOME="$tmp/config" XDG_CACHE_HOME="$tmp/cache"
export PATH="$PWD:$PATH"
for shell in bash zsh fish; do
    ./swell --completion "$shell" >"$tmp/$shell"
    [[ -s $tmp/$shell ]]
    if ! command -v "$shell" >/dev/null; then
        echo "[SKIP] $shell unavailable"
        [[ ${SWELL_REQUIRE_SHELLS:-0} != 1 ]]
        continue
    fi
    "$shell" -n "$tmp/$shell"
    case $shell in
        bash)
            bash --norc -ec '
                source "$HOME/bash"
                COMP_WORDS=(swell --sel); COMP_CWORD=1; _swell
                [[ ${COMPREPLY[*]} == --self-test ]]
                COMP_WORDS=(swell --lis); _swell
                [[ ${COMPREPLY[*]} == --list-profiles ]]
                COMP_WORDS=(swell --doctor --rep); COMP_CWORD=2; _swell
                [[ ${COMPREPLY[*]} == --report ]]
                COMP_WORDS=(swell --completion f); _swell
                [[ ${COMPREPLY[*]} == fish ]]
                COMP_WORDS=(swell --debug demo --); COMP_CWORD=3; _swell
                [[ ${#COMPREPLY[@]} == 0 ]]
            ' ;;
        zsh)
            zsh -fec '
                autoload -Uz compinit
                compinit -D -i
                source "$HOME/zsh"
                [[ ${_comps[swell]} == _swell ]]
                compadd() { print -r -- "$@" }
                words=(swell --); CURRENT=2
                [[ $(_swell) == *--self-test* ]]
                [[ $(_swell) == *--list-profiles* ]]
                words=(swell --doctor --); CURRENT=3
                [[ $(_swell) == *--report* ]]
                words=(swell --update-bridge --); CURRENT=3
                [[ $(_swell) == *--upstream* ]]
            ' ;;
        fish)
            # Expand HOME inside the test shell.
            # shellcheck disable=SC2016
            fish -N -c '
                source "$HOME/fish"
                complete -C "swell --sel" | grep -q "^--self-test"; or exit 1
                complete -C "swell --lis" | grep -q "^--list-profiles"; or exit 1
                complete -C "swell --doctor --rep" | grep -q "^--report"; or exit 1
                complete -C "swell --update-bridge --up" | grep -q "^--upstream"; or exit 1
                complete -C "swell --completion fi" | grep -q "^fish"; or exit 1
            ' ;;
    esac
    echo "[PASS] $shell completions"
done
