"""The Config: the user's own file, laid over the Preset it picks, laid over the Default theme."""
import hashlib
import os
import re

from purrline import schema
from purrline.clock import format_time
from purrline.files import write_whole
from purrline.paths import folder
from purrline import plugin_settings as plugin
from purrline.terminal import shows_unicode
from purrline.theme import DEFAULT_PRESET, PRESETS_DIR, load_preset, preset_names, read_json, UNREADABLE


# Upgrades of older Configs, in memory: MIGRATIONS[n - 1] turns a version n Config into version n + 1.
# The current version is one past the last; a Config without a version is read as the current one.
MIGRATIONS = []

LOG_LIMIT = 64 * 1024  # The warnings log's most bytes; the newest entries are kept.
# Where a log entry starts: its time, on a line of its own (its warnings are indented).
_ENTRY_START = re.compile(rb"\n(?=[^ ])")
PLUGIN_SETTINGS = "plugin settings: %s"  # Where a warning about an option picked in /plugin comes from.


def path(environ):
    """The Config file: PURRLINE_CONFIG names another one (tests, preview), else config.json in purrline's folder."""
    return environ.get("PURRLINE_CONFIG") or os.path.join(folder(environ), "config.json")


def migrate(config, migrations, warnings):
    """The Config upgraded, step by step, from its version to the current one."""
    current = len(migrations) + 1
    version_field = schema.Number(whole=True, low=1, high=current)
    version = version_field.check(config.get("version", current), current, "version", warnings)
    for step in migrations[version - 1:]:
        config = step(config)
    return dict(config, version=current)


def resolve(config, environ=None, presets_dir=PRESETS_DIR, migrations=MIGRATIONS, forced_preset=None,
            plugin_settings=None):
    """The Theme and the warnings: the Default theme, then the Preset the Config picks (or forced_preset), then the
    Plugin settings ({option: value}, as Claude Code gives them), then the Config.

    The Plugin settings fill in what the Config doesn't set: the Preset picked there too. An older Config is upgraded first. Each layer is checked against the schema; a bad or unknown
    value keeps the layer below's. When Unicode is off (the unicode setting, and for auto the locale
    in environ; none given, none set), each layer's ASCII overlay goes on right after that layer, so
    it never covers a later layer's look: the kitty ASCII cat never replaces a Config's own Frames.
    """
    layers = (config, presets_dir, migrations, forced_preset, plugin_settings or {})
    theme, warnings = _stack(*layers, ascii=False)
    if shows_unicode(theme["unicode"], environ or {}):
        return theme, warnings
    # Whether Unicode is on comes out of the stack itself, so in ASCII it is built a second time.
    return _stack(*layers, ascii=True)


def _stack(config, presets_dir, migrations, forced_preset, plugin_settings, ascii):
    """The layers, each over the one before, with their ASCII overlays when ascii; and the warnings.

    forced_preset, when given, is the Preset whatever the Config picks (preview --preset), checked by the caller.
    """
    warnings = []
    theme = _layer_over({}, load_preset(DEFAULT_PRESET, presets_dir), ascii, warnings)
    # The schema's "preset" field documents it; which names exist depends on the Presets folder.
    presets = schema.Choice(preset_names(presets_dir))
    plugin_settings = dict(plugin_settings)
    picked = presets.check(plugin_settings.pop("preset", DEFAULT_PRESET), DEFAULT_PRESET, PLUGIN_SETTINGS % "preset",
                           warnings)
    if isinstance(config, dict):
        config = migrate(config, migrations, warnings)
        picked = presets.check(config.pop("preset", picked), picked, "preset", warnings)
    picked = forced_preset or picked
    if picked != DEFAULT_PRESET:
        theme = _layer_over(theme, load_preset(picked, presets_dir), ascii, warnings)
    theme = _layer_over(theme, _plugin_layer(plugin_settings, theme, warnings), ascii, warnings)
    return _layer_over(theme, config, ascii, warnings), warnings


def _plugin_layer(plugin_settings, theme, warnings):
    """The Plugin settings (all but the Preset) as a Config, each value checked by the Config setting it fills in.

    A bad one keeps theme's, the layer below's, with a warning naming the option as /plugin shows it.
    """
    layer = {}
    for option, value in plugin_settings.items():
        where = PLUGIN_SETTINGS % option
        if option not in plugin.OPTIONS:
            warnings.append("%s: not a setting purrline knows; left out" % where)
            continue
        *groups, name = plugin.OPTIONS[option]
        field, below, into = schema.THEME, theme, layer
        for group in groups:
            field, below, into = field.fields[group], below[group], into.setdefault(group, {})
        into[name] = field.fields[name].check(value, below[name], where, warnings)
    return layer


def _layer_over(theme, layer, ascii, warnings):
    """theme with layer checked over it, then the layer's own ASCII overlay when ascii.

    The overlay is checked either way, so its warnings don't change with the locale.
    """
    overlay = schema.MISSING
    if isinstance(layer, dict):
        layer = dict(layer)
        overlay = layer.pop("ascii", schema.MISSING)
    theme = schema.THEME.check(layer, theme, "", warnings)
    if overlay is schema.MISSING:
        return theme
    overlaid = schema.ASCII.check(overlay, theme, "ascii", warnings)
    return overlaid if ascii else theme


def load(environ, forced_preset=None, given=schema.MISSING):
    """The Theme from the user's own Config over their Plugin settings, and the warnings about it. No Config file:
    the Default theme.

    given, when given, is a Config to use instead of the user's own (preview --config). forced_preset, when given,
    is the Preset under it whatever the Config picks (see resolve).
    """
    settings, warnings = _plugin_settings(environ)
    config = given
    if config is schema.MISSING:
        config_path = path(environ)
        try:
            config = read_json(config_path)
        except FileNotFoundError:
            config = {}
        except UNREADABLE as problem:
            config = {}
            instead = ("the %s Preset" % forced_preset if forced_preset
                       else "the Plugin settings" if settings else "the Default theme")
            warnings.append("%s can't be read (%s); using %s" % (config_path, problem, instead))
    theme, more = resolve(config, environ, forced_preset=forced_preset, plugin_settings=settings)
    return theme, warnings + more


def _plugin_settings(environ):
    """The Plugin settings the SessionStart hook kept, and the warnings about the file. No file: none set."""
    settings_path = plugin.path(environ)
    try:
        settings = read_json(settings_path)
    except FileNotFoundError:
        return {}, []
    except UNREADABLE as problem:
        return {}, ["%s can't be read (%s); left out" % (settings_path, problem)]
    problem = schema.Object({}).problem(settings)
    if problem:
        return {}, ["%s: %s; left out" % (settings_path, problem)]
    return settings, []


def log_warnings(warnings, environ, now):
    """Add the warnings to the warnings log in purrline's folder, once: only when they differ from the last ones logged.

    The Status line reruns every second, in every open session, so the last warnings logged are remembered (a
    fingerprint in warnings.seen) and the log grows only when they change. A run without warnings leaves it be:
    a session with none mustn't make another session's warnings new again every second.
    Never raises, whatever is in warnings.seen: the line must still draw.
    """
    if not warnings:
        return
    try:
        where = folder(environ)
        seen_path = os.path.join(where, "warnings.seen")
        # A warning can quote half of a character from the Config (a lone surrogate), which plain UTF-8 can't hold.
        # The log writes it as its escape, \ud800; the fingerprint keeps it as it is, so a Config that types
        # \ud800 out instead is still a change.
        fingerprint = hashlib.sha256("\n".join(warnings).encode("utf-8", "surrogatepass")).hexdigest().encode("ascii")
        try:
            with open(seen_path, "rb") as f:
                seen = f.read()
        except OSError:
            seen = b""
        if seen == fingerprint:
            return
        # Every line after the time indented, a warning's own next lines (a traceback's) further.
        lines = "".join("  %s\n" % warning.replace("\n", "\n    ") for warning in warnings)
        entry = format_time("%Y-%m-%d %H:%M:%S", now) + "\n" + lines
        os.makedirs(where, exist_ok=True)
        _append_capped(os.path.join(where, "warnings.log"), entry.encode("utf-8", "backslashreplace"))
        write_whole(seen_path, fingerprint)
    except Exception:
        pass


def _append_capped(log_path, entry):
    """Append entry; past LOG_LIMIT, drop the oldest entries whole.

    An entry alone past LOG_LIMIT keeps its time and as many of its first warnings as fit.
    """
    if len(entry) > LOG_LIMIT:
        entry = entry[:entry.rfind(b"\n", 0, LOG_LIMIT) + 1]
    try:
        with open(log_path, "rb") as f:
            old = f.read()
    except FileNotFoundError:
        old = b""
    first_kept = len(old) + len(entry) - LOG_LIMIT
    if first_kept > 0:
        # The first entry starting at first_kept or later: a newline just before it, no indent.
        start = _ENTRY_START.search(old, first_kept - 1)
        old = old[start.end():] if start else b""
    write_whole(log_path, old + entry)
