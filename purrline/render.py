"""Status line data + Theme -> the printed line."""
from purrline.clock import format_time
from purrline.color import pick
from purrline.terminal import visible_width


def _frame_starts(theme):
    """When each Frame starts, in seconds from the start of the loop, and the loop's length.

    A Frame lasts its own duration or the interval, rounded half up to whole seconds (Claude Code
    redraws at most once a second), and at least one second.
    """
    starts, total = [], 0
    for frame in theme["frames"]:
        starts.append(total)
        total += max(1, int(frame.get("duration", theme["interval"]) + 0.5))
    return starts, total


def mascot(theme, now, ink):
    """The Idle loop, driven by the wall clock (stateless)."""
    starts, total = _frame_starts(theme)
    into_loop = now % total
    frame = theme["frames"][max(i for i, start in enumerate(starts) if start <= into_loop)]
    extra = frame.get("extra", "")
    # The Extra takes the Mascot's colour unless the Theme gives it one: setting the Mascot's colour recolours all of it.
    extra_color = theme.get("extra_color", theme["color"])
    if extra_color == theme["color"]:
        # One span, as the original line drew it.
        return ink.paint([(frame["text"] + extra, theme["color"])])
    return ink.paint([(frame["text"], theme["color"]), (extra, extra_color)])


def idle_loop_clocks(theme, now):
    """One clock reading per Frame, from the start of the Idle loop that now falls in."""
    starts, total = _frame_starts(theme)
    return [now - now % total + start for start in starts]


def usage_meter(theme, window, limits, ink):
    """A Usage meter for one rate-limit window, or None when Claude Code sent no data for it."""
    used = (limits.get(window) or {}).get("used_percentage")
    if used is None:
        return None
    resets_at = limits[window].get("resets_at")
    labels = theme["windows"][window]
    # Rounded like printf's %.0f, as the original line did. Threshold colours follow this shown number.
    pct = int("%.0f" % used)

    def painted(text, color_key):
        return ink.paint([(text, pick(theme[color_key], pct))])

    parts = {
        "label": painted(labels["label"], "label_color"),
        "bar": ink.paint(bar_glyphs(theme["bar"], pct)),
        "percentage": painted(str(pct) + theme["percent_suffix"], "percent_color"),
    }
    if resets_at is not None:
        reset_time = format_time(labels["reset_format"], int(resets_at))
        parts["reset_time"] = painted(theme["reset_icon"] + reset_time, "reset_color")
    return theme["between_parts"].join(parts[name] for name in theme["parts"] if name in parts)


def bar_glyphs(bar, pct):
    """The Bar as (glyph, colour) spans: full cells, then a partial glyph for the part-filled cell, then empty cells.

    With n partial glyphs each cell fills in n + 1 levels; the filled levels are rounded half up.
    A last partial glyph equal to the filled one is the full cell itself, so it is not counted twice.
    """
    length, partial = bar["length"], bar["partial"]
    if partial and partial[-1] == bar["filled"]:
        partial = partial[:-1]
    levels_per_cell = len(partial) + 1
    levels = max(0, min(length * levels_per_cell, (pct * length * levels_per_cell + 50) // 100))
    full, rest = divmod(levels, levels_per_cell)
    filled_color, empty_color = pick(bar["filled_color"], pct), pick(bar["empty_color"], pct)
    glyphs = [bar["filled"]] * full + ([partial[rest - 1]] if rest else [])
    return [(g, filled_color) for g in glyphs] + [(bar["empty"], empty_color)] * (length - len(glyphs))


def format_count(number_format, n):
    """A token count, shortened from number_format["from"] on, rounded half up (integer maths, no float drift)."""
    if n < number_format["from"]:
        return str(n)
    decimals, divide_by = number_format["decimals"], number_format["divide_by"]
    scaled = (2 * n * 10 ** decimals + divide_by) // (2 * divide_by)
    whole, fraction = divmod(scaled, 10 ** decimals)
    text = str(whole)
    if decimals:
        text += number_format["point"] + str(fraction).zfill(decimals)
    return text + number_format["suffix"]


def context_counter(theme, context_window, ink):
    """Tokens in the context window right now, or None when Claude Code sent no count."""
    tokens = context_window.get("total_input_tokens")
    if tokens is None:
        return None
    tokens = int(tokens)
    return ink.paint([(format_count(theme["number"], tokens), pick(theme["color"], tokens))])


def segment(name, data, theme, now, ink):
    """One Segment by its layout name (or, for custom text, its Theme text), or None when it has nothing to show."""
    if isinstance(name, dict):
        return ink.text(name)
    if name == "mascot":
        return mascot(theme["mascot"], now, ink)
    if name == "context":
        return context_counter(theme["context"], data.get("context_window") or {}, ink)
    return usage_meter(theme["usage"], name, data.get("rate_limits") or {}, ink)


def group(layout, data, theme, now, ink):
    """A Group's Segments that have something to show, with its Separator between them."""
    shown = [segment(name, data, theme, now, ink) for name in layout["segments"]]
    return ink.text(layout["separator"]).join(s for s in shown if s is not None)


def render(data, theme, now, columns, ink):
    """The left group, padding, then the right group ending margin columns before the terminal's edge."""
    layout = theme["layout"]
    left = group(layout["left"], data, theme, now, ink)
    right = group(layout["right"], data, theme, now, ink)
    padding = columns - layout["margin"] - visible_width(left) - visible_width(right)
    return left + " " * max(layout["min_gap"], padding) + right
