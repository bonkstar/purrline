"""Status line data + Theme -> the printed line."""
from purrline.clock import format_time
from purrline.color import by_threshold, paint, theme_text
from purrline.terminal import visible_width


def mascot(theme, now):
    """The Idle loop, driven by the wall clock (stateless)."""
    frames = theme["frames"]
    frame = frames[(now // theme["interval"]) % len(frames)]
    return paint([(frame["text"] + frame.get("extra", ""), theme["color"])])


def idle_loop_clocks(theme, now):
    """One clock reading per Frame, from the start of the Idle loop that now falls in."""
    interval, count = theme["interval"], len(theme["frames"])
    start = now - now % (interval * count)
    return [start + i * interval for i in range(count)]


def usage_meter(theme, window, limits):
    """A Usage meter for one rate-limit window, or None when Claude Code sent no data for it."""
    used = (limits.get(window) or {}).get("used_percentage")
    if used is None:
        return None
    resets_at = limits[window].get("resets_at")
    labels = theme["windows"][window]
    bar = theme["bar"]
    # Rounded like printf's %.0f, as the original line did.
    pct = int("%.0f" % used)
    filled = max(0, min(bar["length"], (pct * bar["length"] + 50) // 100))
    parts = [
        paint([(labels["label"], theme["label_color"])]),
        paint([(bar["filled"], bar["filled_color"])] * filled
              + [(bar["empty"], bar["empty_color"])] * (bar["length"] - filled)),
        paint([(str(pct) + theme["percent_suffix"], theme["percent_color"])]),
    ]
    if resets_at is not None:
        reset_time = format_time(labels["reset_format"], int(resets_at))
        parts.append(paint([(theme["reset_icon"] + reset_time, theme["reset_color"])]))
    return theme["between_parts"].join(parts)


def format_count(number_format, n):
    """A token count, shortened from number_format["from"] on, rounded half up (integer maths, no float drift)."""
    if n < number_format["from"]:
        return str(n)
    decimals = number_format["decimals"]
    step = number_format["divide_by"] // 10 ** decimals
    whole, fraction = divmod((n + step // 2) // step, 10 ** decimals)
    text = str(whole)
    if decimals:
        text += number_format["point"] + str(fraction).zfill(decimals)
    return text + number_format["suffix"]


def context_counter(theme, context_window):
    """Tokens in the context window right now, or None when Claude Code sent no count."""
    tokens = context_window.get("total_input_tokens")
    if tokens is None:
        return None
    tokens = int(tokens)
    return paint([(format_count(theme["number"], tokens), by_threshold(theme["colors"], tokens))])


def segment(name, data, theme, now):
    """One Segment by its layout name, or None when it has nothing to show."""
    if name == "mascot":
        return mascot(theme["mascot"], now)
    if name == "context":
        return context_counter(theme["context"], data.get("context_window") or {})
    return usage_meter(theme["usage"], name, data.get("rate_limits") or {})


def group(names, data, theme, now):
    """The Segments that have something to show, with Separators between them."""
    shown = [segment(name, data, theme, now) for name in names]
    layout = theme["layout"]
    return theme_text(layout["separator"]).join(s for s in shown if s is not None)


def render(data, theme, now, columns):
    """The left group, padding, then the right group ending margin columns before the terminal's edge."""
    layout = theme["layout"]
    left = group(layout["left"], data, theme, now)
    right = group(layout["right"], data, theme, now)
    padding = columns - layout["margin"] - visible_width(left) - visible_width(right)
    return left + " " * max(layout["min_gap"], padding) + right
