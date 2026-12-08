# Fixtures

Each `NAME.json` is status line input with made-up numbers; `NAME.expected` is what the original bash status line printed for it at `COLUMNS=120`, `TZ=UTC`, with its clock pinned (see `OriginalLineTest` for the second each one is drawn at).

One deliberate change: the original measured each Separator as 5 columns while printing 3, so its right edge moved 2 columns left for each Separator shown. purrline measures what it prints and keeps the right edge where the original had it with every Segment shown (12 columns from the edge). In the fixtures with fewer Separators, the padding is shortened to match.
