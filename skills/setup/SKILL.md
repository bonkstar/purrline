---
description: Make purrline your Claude Code status line. Saves the status line you have now, so /purrline:remove can put it back.
disable-model-invocation: true
---

Make purrline the user's status line. Add as few words of your own as you can.

1. Run `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/purrline" setup`. It changes nothing: it says what setup would do.
2. Show the user its output as it is. If it says there is nothing to do, stop there. Otherwise ask whether to go ahead.
3. If they say yes, run `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/purrline" setup --yes` and show its output as it is. If not, say that nothing changed.
