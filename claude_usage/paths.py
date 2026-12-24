"""Where things live. Everything per account sits under Claude Code's config directory."""
import os

APP_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def claude_dir(override=None):
    return override or os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude")


def data_dir(config_dir):
    return os.path.join(config_dir, "claude-usage")


def state_file(config_dir):
    return os.path.join(data_dir(config_dir), "state.json")


def config_file(override=None):
    if override:
        return override
    if os.environ.get("CLAUDE_USAGE_CONFIG"):
        return os.environ["CLAUDE_USAGE_CONFIG"]
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    return os.path.join(base, "claude-usage", "config.json")


def running_manifest():
    """The install record next to the installed copy that is running, or None in a checkout.

    Found from the program's own location, not from CLAUDE_CONFIG_DIR: two config
    directories may share one settings.json, and so one wrapped status line.
    """
    data = os.path.dirname(APP_ROOT)
    if (os.path.basename(data), os.path.basename(APP_ROOT)) != ("claude-usage", "app"):
        return None
    return os.path.join(data, "install.json")
