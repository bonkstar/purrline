# No visual literals in code

Every glyph, colour, string, timing, count and threshold lives in theme files, and the Default theme is just the kitty Preset. The code only reads data and draws what the Theme says. A consequence that looks odd: when even the shipped theme file can't be read, purrline prints an empty line rather than a hard-coded fallback, because a fallback in code would be a visual literal.
