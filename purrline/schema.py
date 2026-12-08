"""Every Theme and Config field, described once: its type and what it does.

This one description checks a Config (a bad or unknown value falls back to that field's default, with a
warning) and documents every field: as the JSON Schema file editors use to autocomplete a Config
(`python3 -m purrline.schema > config.schema.json`), and as the README's Config reference
(`python3 -m purrline.schema --readme`). Defaults are not here: they come from the theme files (ADR 0003).
"""
import json
import math
import os
import re
import sys

from purrline import color
from purrline.theme import DEFAULT_PRESET, load_preset, preset_names


class _Missing:
    def __repr__(self):
        return "MISSING"


MISSING = _Missing()  # No value: a setting nobody set, or a list item to leave out.


def _shown(value):
    text = json.dumps(value, ensure_ascii=False)
    return text if len(text) <= 40 else text[:37] + "..."


def _fallback(default):
    """What happens instead of a bad value, in words."""
    if default is MISSING:
        return "left out"
    text = json.dumps(default, ensure_ascii=False)
    return "using " + text if len(text) <= 40 else "using the default"


def _not(value, kind):
    return "%s is not %s" % (_shown(value), kind)


def _finite(number):
    try:
        return math.isfinite(number)
    except OverflowError:  # A whole number too big for a float: nothing can be done with it.
        return False


def _warn(warnings, where, problem, default):
    warnings.append("%s: %s; %s" % (where or "the Config", problem, _fallback(default)))


class Field:
    """One setting: what it holds (kind, in words, and the JSON types it takes) and what it does (about)."""

    kind = ""
    types = ()

    def __init__(self, about=""):
        self.about = about

    def check(self, value, default, where, warnings):
        """value if it fits this field, else default and a warning naming the field at where."""
        problem = self.problem(value)
        if problem is None:
            return self.clean(value)
        _warn(warnings, where, problem, default)
        return default

    def clean(self, value):
        """A good value as the Theme holds it."""
        return value

    def problem(self, value):
        """What is wrong with value, in words, or None."""
        return None if isinstance(value, self.types) else _not(value, self.kind)

    def describe(self, default=MISSING):
        """This field as JSON Schema: what it does, its default, and what it takes."""
        out = {"description": self.about} if self.about else {}
        if default is not MISSING:
            out["default"] = default
        out.update(self.shape())
        return out

    def shape(self):
        return {}

    def rows(self, where, default=MISSING):
        """This field as rows of the README's Config reference: (where, what it takes, default, what it does)."""
        return [(where, self.kind, default, self.about)]


class Text(Field):
    kind = "text in quotes"
    types = (str,)
    # Control characters (escape codes, line breaks): they would reach the terminal as they are, and could do more
    # there than draw. Colours come from the colour settings. Written as regex escapes, which JSON Schema's patterns
    # read too, so config.schema.json shows them rather than holding the characters themselves.
    CONTROL = r"\u0000-\u001f\u007f-\u009f"
    # Half of a character (a lone surrogate, which JSON lets a file write as "\ud800"): it can't be written out.
    # Not in the JSON Schema's pattern: an editor's regex may read an emoji as two halves, and refuse it.
    HALF_CHARACTERS = r"\ud800-\udfff"

    def problem(self, value):
        problem = super().problem(value)
        if problem is None and re.search("[%s]" % self.CONTROL, value):
            return "%s has a control character (an escape code or a line break), which purrline doesn't draw" % _shown(value)
        if problem is None and re.search("[%s]" % self.HALF_CHARACTERS, value):
            return "%s has half of a character, which can't be written out" % _shown(value)
        return problem

    def shape(self):
        return {"type": "string", "pattern": "^[^%s]*$" % self.CONTROL}


class Choice(Field):
    types = (str,)

    def __init__(self, options, about=""):
        super().__init__(about)
        self.options = options
        self.kind = "one of " + ", ".join(json.dumps(option) for option in options)

    def problem(self, value):
        return None if value in self.options else _not(value, self.kind)

    def shape(self):
        return {"enum": list(self.options)}


class Number(Field):
    types = (int, float)

    def __init__(self, about="", whole=False, low=None, high=None):
        super().__init__(about)
        self.whole, self.low, self.high = whole, low, high
        self.kind = "a whole number" if whole else "a number"
        if low is not None and high is not None:
            self.kind += " from %s to %s" % (low, high)
        elif low is not None:
            self.kind += " of %s or more" % low

    def problem(self, value):
        fits = (
            isinstance(value, self.types) and not isinstance(value, bool) and _finite(value)
            and not (self.whole and value != int(value))
            and not (self.low is not None and value < self.low)
            and not (self.high is not None and value > self.high)
        )
        return None if fits else _not(value, self.kind)

    def clean(self, value):
        # JSON may write a whole number as 2.0.
        return int(value) if self.whole else value

    def shape(self):
        out = {"type": "integer" if self.whole else "number"}
        if self.low is not None:
            out["minimum"] = self.low
        if self.high is not None:
            out["maximum"] = self.high
        return out


class Color(Field):
    kind = "a colour"
    types = (int, str)

    def problem(self, value):
        try:
            color.parse(value)
        except ValueError as reason:
            return "%s is not a colour (%s)" % (_shown(value), reason)
        return None

    def shape(self):
        return {"anyOf": [{"type": "integer", "minimum": 0, "maximum": 255}, {"type": "string", "pattern": color.PATTERN}]}


class Percentage(Field):
    """A percentage in quotes, like "80%", from 0 to 100."""

    kind = 'a percentage from "0%" to "100%"'
    types = (str,)
    PATTERN = r"^[0-9]+(\.[0-9]+)?%$"

    def problem(self, value):
        # fullmatch: re's "$" also matches before a last line break, and "80%\n" isn't a percentage.
        fits = isinstance(value, str) and re.fullmatch(self.PATTERN, value) and float(value[:-1]) <= 100
        return None if fits else _not(value, self.kind)

    def shape(self):
        return {"type": "string", "pattern": self.PATTERN}


class Object(Field):
    """Named settings. Those the Config leaves out keep their defaults; required ones must be there."""

    kind = "a set of settings in { }"
    types = (dict,)

    def __init__(self, fields, about="", required=()):
        super().__init__(about)
        self.fields, self.required = fields, required

    def check(self, value, default, where, warnings):
        if not isinstance(value, dict):
            _warn(warnings, where, self.problem(value), default)
            return default
        out = dict(default) if isinstance(default, dict) else {}
        for key, item in value.items():
            path = "%s.%s" % (where, key) if where else key
            if key not in self.fields:
                _warn(warnings, path, "not a setting purrline knows", MISSING)
                continue
            checked = self.fields[key].check(item, out.get(key, MISSING), path, warnings)
            if checked is MISSING:
                out.pop(key, None)
            else:
                out[key] = checked
        missing = [key for key in self.required if key not in out]
        if missing:
            # A required value that was there but bad has had its warning already.
            for key in missing:
                if key not in value:
                    _warn(warnings, where, "needs %s" % key, default)
            return default
        return out

    def describe(self, default=MISSING):
        # A group's default is its fields' defaults, given with each field.
        out = super().describe()
        out["properties"] = {
            key: field.describe(default.get(key, MISSING) if isinstance(default, dict) else MISSING)
            for key, field in self.fields.items()
        }
        return out

    def shape(self):
        out = {"type": "object", "additionalProperties": False}
        if self.required:
            out["required"] = list(self.required)
        return out

    def rows(self, where, default=MISSING):
        # Its own row only when it says what it is for; its default is given field by field.
        own = super().rows(where) if self.about else []
        defaults = default if isinstance(default, dict) else {}
        return own + [
            row for key, field in self.fields.items()
            for row in field.rows("%s.%s" % (where, key) if where else key, defaults.get(key, MISSING))
        ]


class Overlay(Object):
    """Settings in the shape of the look itself: documented as one row, not as a second copy of the look."""

    def rows(self, where, default=MISSING):
        return Field.rows(self, where, default)


class Named(Field):
    """Settings under names the Config picks, each checked as item. A name set to false is turned off."""

    kind = "a set of named settings in { }"
    types = (dict,)

    def __init__(self, item, about=""):
        super().__init__(about)
        self.item = item

    def check(self, value, default, where, warnings):
        if not isinstance(value, dict):
            _warn(warnings, where, self.problem(value), default)
            return default
        out = dict(default) if isinstance(default, dict) else {}
        for name, item in value.items():
            path = "%s.%s" % (where, name)
            checked = MISSING if item is False else self.item.check(item, out.get(name, MISSING), path, warnings)
            if checked is MISSING:
                out.pop(name, None)
            else:
                out[name] = checked
        return out

    def shape(self):
        return {"type": "object", "additionalProperties": {"anyOf": [
            self.item.describe(), {"const": False, "description": "Turns it off."},
        ]}}

    def rows(self, where, default=MISSING):
        return super().rows(where, default) + self.item.rows(where + ".<name>")


class Reaction(Object):
    """A Reaction: what every one has, and the settings its Trigger needs, checked once laid over its default."""

    NEEDS = {"error": ("duration",), "waiting": (), "high_context": ("threshold",), "high_usage": ("threshold", "window")}

    def check(self, value, default, where, warnings):
        out = super().check(value, default, where, warnings)
        if out is default:
            return out
        needed = [key for key in self.NEEDS[out["trigger"]] if key not in out]
        if needed:
            _warn(warnings, where, "the %s Trigger needs %s" % (out["trigger"], " and ".join(needed)), default)
            return default
        return out

    def shape(self):
        # No required list: a Config may change one setting of a Reaction the Preset already has.
        return {"type": "object", "additionalProperties": False}


class List(Field):
    """Items in order. A bad item is left out; a list left shorter than at_least falls back whole."""

    kind = "a list in [ ]"
    types = (list,)

    def __init__(self, item, about="", at_least=0):
        super().__init__(about)
        self.item, self.at_least = item, at_least

    def check_item(self, value, index, count, where, warnings):
        return self.item.check(value, MISSING, "%s[%d]" % (where, index), warnings)

    def check(self, value, default, where, warnings):
        if not isinstance(value, list):
            _warn(warnings, where, self.problem(value), default)
            return default
        out = [self.check_item(item, i, len(value), where, warnings) for i, item in enumerate(value)]
        out = [item for item in out if item is not MISSING]
        if len(out) < self.at_least:
            _warn(warnings, where, "needs at least %d" % self.at_least, default)
            return default
        return out

    def shape(self):
        out = {"type": "array", "items": self.item.describe()}
        if self.at_least:
            out["minItems"] = self.at_least
        return out

    def rows(self, where, default=MISSING):
        return super().rows(where, default) + (self.item.rows(where + "[]") if isinstance(self.item, Object) else [])


class Thresholds(List):
    """[{up_to, color}, ...]: the first entry whose up_to (inclusive) the number fits under wins."""

    def __init__(self, about=""):
        entry = {"up_to": Number("Up to this number (inclusive)."), "color": Color("The colour.")}
        super().__init__(Object(entry, required=("color",)), about, at_least=1)
        self.inner = Object(entry, required=("up_to", "color"))

    def check_item(self, value, index, count, where, warnings):
        # Only the last entry may leave up_to out (to catch everything above). Checked before the
        # entry itself, so a missing up_to gets one warning that says why.
        where = "%s[%d]" % (where, index)
        if index == count - 1:
            return self.item.check(value, MISSING, where, warnings)
        if isinstance(value, dict) and "up_to" not in value:
            _warn(warnings, where, "only the last entry may leave up_to out", MISSING)
            return MISSING
        return self.inner.check(value, MISSING, where, warnings)


class AnyOf(Field):
    """One of several fields, picked by the value's JSON type (text, number, object or list)."""

    def __init__(self, *options, about=""):
        super().__init__(about)
        self.options = options
        self.kind = " or ".join(option.kind for option in options)

    def check(self, value, default, where, warnings):
        for option in self.options:
            if isinstance(value, option.types):
                return option.check(value, default, where, warnings)
        _warn(warnings, where, _not(value, self.kind), default)
        return default

    def shape(self):
        return {"anyOf": [option.describe() for option in self.options]}


def _numbered(about):
    return AnyOf(
        Color(), Thresholds(),
        about=about + ' One colour, or a list [{"up_to": n, "color": c}, ...] to follow the number:'
        " the first entry whose up_to (inclusive) the number fits under wins; the last may leave up_to out.",
    )


def _frames(about):
    return List(Object({
        "text": Text("The Mascot in this Frame."),
        "extra": Text("A symbol drawn after it, like ♪."),
        "duration": Number("Seconds this Frame stays, instead of the interval.", low=0),
    }, required=("text",)), at_least=1, about=about)


_CUSTOM_TEXT = Object(
    {"text": Text("The text."), "color": Color("Its colour. Left out: the terminal's own.")},
    required=("text",),
    about='Text with a colour: {"text": ..., "color": ...}.',
)


def _piece(about):
    """Text drawn as it is: plain, {"text", "color"}, or a list of those; about says where it goes."""
    return AnyOf(Text(), _CUSTOM_TEXT, List(AnyOf(Text(), _CUSTOM_TEXT)),
                 about=about + ': text, {"text", "color"}, or a list of those.')


def _group(which):
    return Object({
        "segments": List(
            AnyOf(Choice(("mascot", "model", "branch", "five_hour", "seven_day", "cost", "context")), _CUSTOM_TEXT),
            about="The Segments on the %s, in order: mascot, model, branch, five_hour, seven_day, cost, context,"
            ' or custom text {"text": ..., "color": ...}.' % which,
        ),
        "separator": _piece("Drawn between two Segments"),
    }, about="The %s Group." % which)


def _window(name):
    return Object({
        "label": Text("The %s meter's label." % name),
        "reset_format": Text(
            "How the %s Reset time is written: strftime codes like %%a %%I:%%M %%p; %%-I and the like drop the leading zero." % name
        ),
    }, about="The %s Usage meter." % name)


# The look itself, which an ASCII overlay changes too.
_LOOK = {
    "layout": Object({
        "left": _group("left"),
        "right": _group("right"),
        # Ceilings: spaces are drawn by the count, and a huge one fills the memory, not the line.
        "min_gap": Number("Fewest spaces between the left and right Groups.", whole=True, low=0, high=1000),
        "margin": Number(
            "Columns kept free after the right Group, at the terminal's right edge.", whole=True, low=0, high=1000
        ),
        "fallback_width": Number("Terminal width to assume when it can't be found out.", whole=True, low=1, high=1000),
        "drop_order": List(
            Choice(("reset_time", "bar", "label", "percentage", "effort", "mascot", "model", "branch", "five_hour",
                    "seven_day", "cost", "context", "text")),
            about="What goes, first to last, when the terminal is too narrow, until the line fits: Usage meter Parts"
            " (reset_time, bar, label, percentage, in both meters), the Model name's effort, Segments (mascot, model,"
            " branch, five_hour, seven_day, cost, context),"
            " or text (every custom-text Segment). What isn't listed always stays.",
        ),
    }, about="Where the Segments go."),
    "mascot": Object({
        "color": Color("The Mascot's colour, and its Extras' unless extra_color is set."),
        "extra_color": Color("The Extras' own colour. Left out: the Mascot's colour."),
        "interval": Number(
            "Seconds each Frame stays unless it has its own duration. Rounded to whole seconds: Claude Code redraws once a second.",
            low=0,
        ),
        "frames": _frames("The Idle loop: its Frames, in order."),
        "reactions": Named(Reaction({
            "priority": Number("When several Reactions are on at once, the highest priority shows."),
            "trigger": Choice(
                tuple(Reaction.NEEDS),
                about="What turns it on: error (a tool call failed, or a turn ended on an API error), waiting"
                " (Claude needs you: its turn ended or a permission prompt is open), high_context, high_usage.",
            ),
            "frames": _frames("Its Frames, in order, shown in turn like the Idle loop's."),
            "color": Color("Its colour, and its Extras'. Left out: the Mascot's."),
            "extra_color": Color("Its Extras' own colour."),
            "duration": Number("error: seconds it shows after the Error.", low=0),
            "delay": Number("waiting: seconds Claude must have waited before it shows. Left out: none.", low=0),
            "threshold": AnyOf(
                Number(low=0), Percentage(),
                about="On at or above this. high_context: tokens in the context window, or a percentage like"
                ' "80%" of what Claude Code allows before it compacts. high_usage: the Usage meter\'s percentage.',
            ),
            "window": Choice(("five_hour", "seven_day"), about="high_usage: the Usage meter it watches."),
        }, required=("priority", "trigger", "frames")), about=(
            "The Mascot's Reactions, by name: Frames shown instead of the Idle loop while their Trigger is on."
            " Add one under a new name; set one to false to turn it off."
        )),
    }, about="The animated text character."),
    "usage": Object({
        "parts": List(
            Choice(("label", "bar", "percentage", "reset_time")),
            about="The Parts each Usage meter shows, in order: label, bar, percentage, reset_time.",
        ),
        "between_parts": Text("Drawn between two Parts."),
        "label_color": _numbered("The label's colour."),
        "percent_suffix": Text("Drawn after the percentage."),
        "percent_color": _numbered("The percentage's colour."),
        "bar": Object({
            "length": Number("Cells in the Bar.", whole=True, low=1, high=100),
            "filled": Text("A full cell."),
            "empty": Text("An empty cell."),
            "partial": List(
                Text(),
                about="Glyphs for a part-filled cell, least filled first, like ▏▎▍▌▋▊▉. Empty: cells are full or empty.",
            ),
            "filled_color": _numbered("Full and part-filled cells' colour."),
            "empty_color": _numbered("Empty cells' colour."),
            "start": _piece("Drawn before the first cell, like ["),
            "end": _piece("Drawn after the last cell, like ]"),
        }, about="The Bar, which fills with the percentage."),
        "reset_icon": Text("Drawn before the Reset time."),
        "reset_color": _numbered("The Reset time's colour."),
        "windows": Object(
            {"five_hour": _window("5-hour"), "seven_day": _window("7-day")},
            about="What differs between the two Usage meters.",
        ),
    }, about="The Usage meters: how much of the 5-hour and 7-day limits is used."),
    "context": Object({
        "number": Object({
            "from": Number("Counts from this on are shortened.", whole=True, low=0),
            "divide_by": Number("A shortened count is divided by this.", whole=True, low=1),
            "decimals": Number("Decimals in a shortened count.", whole=True, low=0, high=6),
            "point": Text("The decimal point."),
            "suffix": Text("Drawn after a shortened count, like k."),
        }, about="How the count is written, such as 106.6k."),
        "color": _numbered("The count's colour."),
    }, about="The Context counter: tokens in the context window right now."),
    "cost": Object({
        "show": Choice(
            ("auto", "always", "never"),
            about="When it shows: always, never, or auto (only when neither Usage meter has data, as for API-credits"
            " users, and the amount is above zero).",
        ),
        "prefix": Text("Drawn before the amount, like $."),
        "decimals": Number("Decimals in the amount.", whole=True, low=0, high=6),
        "point": Text("The decimal point."),
        "color": _numbered("The amount's colour."),
    }, about=(
        "The Session cost: what this session would cost at API prices, in US dollars, as Claude Code estimates it."
        " Real money only for API-credits users."
    )),
    "model": Object({
        "show": Choice(("always", "never"), about="When it shows: always, or never."),
        "parts": List(
            Choice(("name", "effort")),
            about="The Parts it shows, in order: name, effort (the Effort level, like high, when Claude Code sends one).",
        ),
        "between_parts": Text("Drawn between two Parts."),
        "name_color": Color("The name's colour."),
        "effort_color": Color("The Effort level's colour."),
    }, about="The Model name: the model Claude Code is using, as Claude Code names it, like Opus. Off unless show is always."),
    "branch": Object({
        "show": Choice(("always", "never"), about="When it shows: always, or never."),
        "icon": Text("Drawn before the branch, like ⎇."),
        "color": Color("Its colour, the icon's too."),
        "commit_length": Number(
            "With no branch checked out (a detached HEAD): how many characters of the commit id show. 0 leaves it out.",
            whole=True, low=0, high=64,
        ),
    }, about=(
        "The Git branch of the folder Claude Code is in, read from the repo's files (git itself never runs)."
        " Off unless show is always."
    )),
}

ASCII = Overlay(_LOOK, about=(
    "ASCII stand-ins for this file's glyphs, in the same shape as the look, laid over it right after it when"
    " Unicode is off (see unicode). What it doesn't name stays."
))

THEME = Object({
    "$schema": Text("Where editors find the JSON Schema for this file, for autocomplete. purrline ignores it."),
    "version": Number("The Config's schema version. Left out: the current one.", whole=True, low=1),
    # Checked by config.resolve against the Presets purrline ships; here for the documentation.
    "preset": Text("The Preset under this Config. One field switches the whole look; the Config changes what it names."),
    "color": Choice(
        ("auto", "always", "never"),
        about="Draw colours: always, never, or auto (not when NO_COLOR is set or TERM is dumb).",
    ),
    "unicode": Choice(
        ("auto", "always", "never"),
        about="Draw Unicode glyphs: always, never (the ascii overlays instead), or auto (not when the locale,"
        " the first of LC_ALL, LC_CTYPE and LANG that is set, isn't UTF-8).",
    ),
    **_LOOK,
    "ascii": ASCII,
}, about="A purrline Config: any part of a Theme, laid over the Preset it picks.")


def _documented():
    """THEME and its defaults as the docs give them: the Default theme's values, and the Presets shipped."""
    preset = Choice(tuple(preset_names()), about=THEME.fields["preset"].about)
    return Object(dict(THEME.fields, preset=preset), about=THEME.about), dict(load_preset(DEFAULT_PRESET), preset=DEFAULT_PRESET)


def json_schema():
    """The JSON Schema of a Config, with the Default theme's values as defaults."""
    theme, defaults = _documented()
    out = {"$schema": "http://json-schema.org/draft-07/schema#", "title": "purrline Config"}
    out.update(theme.describe(defaults))
    return out


REFERENCE_START = "<!-- Config reference: made from purrline/schema.py by python3 -m purrline.schema --readme -->"
REFERENCE_END = "<!-- End of the Config reference -->"
LONGEST_DEFAULT_SHOWN = 70  # Characters; a longer default is a link to the Default theme's file instead.


def _default_cell(default):
    if default is MISSING:
        return ""
    text = json.dumps(default, ensure_ascii=False)
    return "`%s`" % text if len(text) <= LONGEST_DEFAULT_SHOWN else "see [{0}.json](presets/{0}.json)".format(DEFAULT_PRESET)


def _table(rows):
    lines = ["| Setting | Takes | Default | What it does |", "|---|---|---|---|"]
    for where, kind, default, about in rows:
        cells = ("`%s`" % where, kind, _default_cell(default), about)
        lines.append("| %s |" % " | ".join(cell.replace("|", "\\|") for cell in cells))
    return "\n".join(lines)


def reference():
    """The README's Config reference, in Markdown: the top-level settings, then one table per group of them."""
    theme, defaults = _documented()
    top, groups = [], []
    for key, field in theme.fields.items():
        rows = field.rows(key, defaults.get(key, MISSING))
        if len(rows) == 1:
            top += rows
        else:  # A group: what it is for, then its settings (all rows but its own, which it has only with an about).
            settings = [row for row in rows if row[0] != key]
            groups.append("\n\n".join(part for part in ("### `%s`" % key, field.about, _table(settings)) if part))
    return "\n\n".join(["### Top level\n\n" + _table(top)] + groups) + "\n"


def with_reference(readme):
    """The README's text with the Config reference between its markers made anew."""
    before, rest = readme.split(REFERENCE_START, 1)
    after = rest.split(REFERENCE_END, 1)[1]
    return "%s%s\n\n%s\n%s%s" % (before, REFERENCE_START, reference(), REFERENCE_END, after)


if __name__ == "__main__":
    if sys.argv[1:] == ["--readme"]:
        path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "README.md")
        with open(path, encoding="utf-8") as f:
            text = with_reference(f.read())
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
    else:
        print(json.dumps(json_schema(), indent=2, ensure_ascii=False))
