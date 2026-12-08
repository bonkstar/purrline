"""Status line data + Theme -> the printed line."""
import math
import re

from purrline.clock import format_time
from purrline.color import pick
from purrline.schema import Text
from purrline.terminal import visible_width

# Not drawn from Claude Code's data: control characters, half characters (surrogates, which can't be written
# out), and the marks that turn the direction of the text after them.
_NOT_DRAWN = re.compile("[%s]" % (Text.CONTROL + Text.HALF_CHARACTERS + r"\u061c\u200e\u200f\u202a-\u202e\u2066-\u2069"))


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
    """The Mascot's Frames in turn, driven by the clock (stateless): the Idle loop, or a Reaction's look."""
    starts, total = _frame_starts(theme)
    into_loop = now % total
    frame = theme["frames"][max(i for i, start in enumerate(starts) if start <= into_loop)]
    extra = frame.get("extra", "")
    # The Extra takes the Mascot's colour unless the Theme gives it one: setting the Mascot's colour recolours all of it.
    extra_color = theme.get("extra_color", theme["color"])
    if extra_color == theme["color"] or not extra:
        # One span, as the original line drew it.
        return ink.paint([(frame["text"] + extra, theme["color"])])
    return ink.paint([(frame["text"], theme["color"]), (extra, extra_color)])


def shown_percentage(used):
    """A Usage meter's percentage as shown: rounded like printf's %.0f, as the original line did."""
    return int("%.0f" % used)


def as_number(value):
    """A number from Claude Code's data (one sent as text counts), or None: what isn't one is treated as missing.

    true and false aren't numbers, though Python reads them as 1 and 0.
    """
    if isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return number if math.isfinite(number) else None


def _at_or_above(value, threshold):
    """A count at or above the threshold; no number isn't."""
    number = as_number(value)
    return number is not None and number >= threshold


def _trigger_since(reaction, data, state, now):
    """When the Reaction's Trigger turned on (its Frames count from there), or None while it is off.

    A condition (High context, High usage) has no start: its Frames follow the clock, like the Idle loop's.
    Error and Waiting come from what the hooks recorded (state).
    """
    trigger, threshold = reaction["trigger"], reaction.get("threshold")
    percentage = isinstance(threshold, str)
    if percentage:
        threshold = float(threshold[:-1])
    if trigger == "high_context":
        context = data.get("context_window") or {}
        on = _at_or_above(context.get("used_percentage" if percentage else "total_input_tokens"), threshold)
        return 0 if on else None
    if trigger == "high_usage":
        used = as_number(((data.get("rate_limits") or {}).get(reaction["window"]) or {}).get("used_percentage"))
        return 0 if used is not None and shown_percentage(used) >= threshold else None
    if trigger == "error":
        happened = state.get("error")
        return happened if happened is not None and 0 <= now - happened < reaction["duration"] else None
    waiting = state.get("waiting")
    if waiting is None:
        return None
    since = waiting + reaction.get("delay", 0)  # No delay given: none (the kitty Preset gives its own).
    return since if now >= since else None


def mascot_look(theme, data, state, now):
    """The Mascot's look right now, and the time its Frames count from.

    The highest-priority Reaction whose Trigger is on (the first given, on a tie), else the Idle loop.
    """
    best = None
    for reaction in theme["reactions"].values():
        since = _trigger_since(reaction, data, state, now)
        if since is not None and (best is None or reaction["priority"] > best[0]["priority"]):
            best = reaction, since
    if best is None:
        return theme, 0
    reaction, since = best
    return reaction_look(theme, reaction), since


def reaction_look(theme, reaction):
    """The Mascot's Theme with a Reaction's Frames, and its colours, in place of the Idle loop's.

    A Reaction's colour covers its Extras too, unless it gives them their own.
    """
    look = dict(theme, frames=reaction["frames"])
    if "color" in reaction:
        look["color"] = reaction["color"]
        look.pop("extra_color", None)
    if "extra_color" in reaction:
        look["extra_color"] = reaction["extra_color"]
    return look


def frame_clocks(theme, now):
    """One clock reading per Frame of the Mascot's look, from the start of its loop that now falls in."""
    starts, total = _frame_starts(theme)
    return [now - now % total + start for start in starts]


def usage_meter(theme, window, limits, ink, hidden):
    """A Usage meter for one rate-limit window, without the hidden Parts, or None when it has nothing to show."""
    used = as_number((limits.get(window) or {}).get("used_percentage"))
    if used is None:
        return None
    resets_at = as_number(limits[window].get("resets_at"))
    labels = theme["windows"][window]
    pct = shown_percentage(used)  # Threshold colours follow the shown number.
    bar = theme["bar"]

    def painted(text, color_key):
        return ink.paint([(text, pick(theme[color_key], pct))])

    parts = {
        "label": painted(labels["label"], "label_color"),
        "bar": ink.text(bar["start"]) + ink.paint(bar_glyphs(bar, pct)) + ink.text(bar["end"]),
        "percentage": painted(str(pct) + theme["percent_suffix"], "percent_color"),
    }
    if resets_at is not None:
        reset_time = format_time(labels["reset_format"], int(resets_at))
        parts["reset_time"] = painted(theme["reset_icon"] + reset_time, "reset_color")
    return joined_parts(theme, parts, hidden)


def joined_parts(theme, parts, hidden):
    """A Segment's Parts that have something to show, in the Theme's order, without the hidden ones, or None."""
    shown = [parts[name] for name in theme["parts"] if name in parts and name not in hidden]
    return theme["between_parts"].join(shown) if shown else None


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
    tokens = as_number(context_window.get("total_input_tokens"))
    if tokens is None:
        return None
    tokens = int(tokens)
    return ink.paint([(format_count(theme["number"], tokens), pick(theme["color"], tokens))])


def _has_usage(data):
    """Whether either Usage meter has a number to show: Claude Code sends them only to subscribers."""
    limits = data.get("rate_limits") or {}
    return any(as_number((limits.get(window) or {}).get("used_percentage")) is not None for window in ("five_hour", "seven_day"))


def session_cost(theme, data, ink):
    """What the session would cost at API prices, or None: not shown now (theme["show"]), or no amount from zero up.

    auto shows it only when neither Usage meter has data, as for an API-credits user, and from one shown cent on:
    a subscriber has no rate_limits before the first reply either, when the cost is still nothing.
    """
    if theme["show"] == "never":
        return None
    cost = data.get("cost")
    usd = as_number(cost.get("total_cost_usd")) if isinstance(cost, dict) else None
    if usd is None or usd < 0:
        return None
    shown = "%.*f" % (theme["decimals"], abs(usd))  # abs: -0.0 would show as -0.00.
    if theme["show"] == "auto" and (float(shown) == 0 or _has_usage(data)):
        return None
    whole, _, fraction = shown.partition(".")
    text = theme["prefix"] + whole + (theme["point"] + fraction if fraction else "")
    return ink.paint([(text, pick(theme["color"], float(shown)))])  # Threshold colours follow the shown amount.


def drawable(text):
    """Text from Claude Code's data, or from a folder, that can be drawn as it is, else None.

    Not text, blank, or with a character that isn't drawn (_NOT_DRAWN): an escape code or a line break would reach
    the terminal.
    """
    if not isinstance(text, str) or not text.strip() or _NOT_DRAWN.search(text):
        return None
    return text


def model_name(theme, data, ink, hidden):
    """The model Claude Code is using, by its display name, with its effort level beside it when Claude Code sends one.

    None: off, or no name to draw (an effort level alone says nothing). No effort level (the model has no effort
    setting): the name alone.
    """
    if theme["show"] != "always":
        return None
    model, effort = data.get("model"), data.get("effort")
    name = drawable(model.get("display_name")) if isinstance(model, dict) else None
    if name is None:
        return None
    parts = {"name": ink.paint([(name, theme["name_color"])])}
    level = drawable(effort.get("level")) if isinstance(effort, dict) else None
    if level is not None:
        parts["effort"] = ink.paint([(level, theme["effort_color"])])
    return joined_parts(theme, parts, hidden)


def git_branch(theme, head, ink):
    """The git branch Claude Code's folder is on, or on a detached HEAD the start of the commit id; None: off, or none."""
    if theme["show"] != "always" or head is None:
        return None
    name = drawable(head["branch"] if "branch" in head else head["commit"][:theme["commit_length"]])
    return None if name is None else ink.paint([(theme["icon"] + name, theme["color"])])


def segment(name, data, theme, now, ink, state, hidden, head):
    """One Segment by its layout name (or, for custom text, its Theme text), or None when it has nothing to show.

    hidden: the Segments and Parts the Drop order has taken away; "text" stands for every custom-text Segment.
    """
    if isinstance(name, dict):
        return None if "text" in hidden else ink.text(name)
    if name in hidden:
        return None
    if name == "mascot":
        look, since = mascot_look(theme["mascot"], data, state, now)
        return mascot(look, now - since, ink)
    if name == "cost":
        return session_cost(theme["cost"], data, ink)
    if name == "model":
        return model_name(theme["model"], data, ink, hidden)
    if name == "branch":
        return git_branch(theme["branch"], head, ink)
    if name == "context":
        return context_counter(theme["context"], data.get("context_window") or {}, ink)
    return usage_meter(theme["usage"], name, data.get("rate_limits") or {}, ink, hidden)


def group(layout, data, theme, now, ink, state, hidden, head):
    """A Group's Segments that have something to show, with its Separator between them."""
    shown = [segment(name, data, theme, now, ink, state, hidden, head) for name in layout["segments"]]
    return ink.text(layout["separator"]).join(s for s in shown if s is not None)


def render(data, theme, now, columns, ink, state=None, head=None):
    """The left group, padding, then the right group ending margin columns before the terminal's edge.

    When they don't fit, the Drop order's Parts and Segments go, one at a time, until they do (or none is left).
    state: what the hooks recorded for this session (see purrline.state), for the Mascot's Reactions.
    head: the git HEAD of Claude Code's folder (see purrline.git), for the Git branch.
    """
    layout = theme["layout"]
    state, hidden = state or {}, set()
    # Each name once: a name listed again has nothing left to take away, only a redraw to cost.
    for next_to_drop in list(dict.fromkeys(layout["drop_order"])) + [None]:
        left = group(layout["left"], data, theme, now, ink, state, hidden, head)
        right = group(layout["right"], data, theme, now, ink, state, hidden, head)
        padding = columns - layout["margin"] - visible_width(left) - visible_width(right)
        if padding >= layout["min_gap"] or next_to_drop is None:
            break
        hidden.add(next_to_drop)
    return left + " " * max(layout["min_gap"], padding) + right
