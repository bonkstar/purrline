# Reactions read a hook-written state file, not the status line input

Claude Code's status line input has no field for "a tool failed" or "Claude is waiting for you". So purrline ships plugin hooks (tool failure, turn end, API error, permission prompt, prompt submit) that write a tiny per-session state file, and the renderer reads it. The hooks print nothing and exit 0, so they cost no tokens and nothing polls.

## Considered Options

- **Read the end of the transcript file** (its path is in the status line input). Rejected: the transcript is written asynchronously and lags, its format is undocumented, and permission prompts never appear in it.
- **Write a mod instead of a status line command.** Rejected: mods can't draw into the status line row, only their own rows above the prompt, and there is no documented mod event for "waiting for input".
