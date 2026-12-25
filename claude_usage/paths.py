"""Where things live. Everything per account sits under Claude Code's config directory."""
import os


def claude_dir(override=None):
    return override or os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude")


def state_file(config_dir):
    # Version 1 of this tool used state.json there.
    return os.path.join(config_dir, "claude-usage", "usage.json")


def config_file(override=None):
    if override:
        return override
    if os.environ.get("CLAUDE_USAGE_CONFIG"):
        return os.environ["CLAUDE_USAGE_CONFIG"]
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    return os.path.join(base, "claude-usage", "config.json")
