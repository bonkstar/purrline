#!/usr/bin/env bash
# purrline's demo: the Idle loop, then every Reaction, drawn by preview with made-up numbers.
# docs/demo.tape records it with vhs; the README gives the asciinema steps. Runs from any folder.
set -eu
root=$(cd "$(dirname "$0")/.." && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
export PURRLINE_CONFIG="$tmp/config.json"  # No such file: the Default theme, whatever your own Config says.
unset NO_COLOR

# scene SECONDS CAPTION [preview options]: redraw the caption and the line every second, as Claude Code does.
scene() {
  local seconds=$1 caption=$2 line
  shift 2
  for _ in $(seq "$seconds"); do
    line=$(python3 "$root/scripts/purrline" preview --columns 90 "$@")
    printf '\033[H\033[J\n  \033[2m%s\033[0m\n\n%s\n' "$caption" "$line"
    sleep 1
  done
}

# 19 seconds in all: docs/demo.tape records for 21, while the last picture holds.
scene 6 "purrline: the Idle loop"
scene 3 "grumpy: a tool call failed" --reaction grumpy
scene 4 "sleepy: Claude waits for you" --reaction sleepy
scene 3 "sweaty: the context window holds 200k tokens or more" --reaction sweaty --tokens 214600
scene 3 "nervous: 5-hour usage at 75% or more" --reaction nervous --five 81
