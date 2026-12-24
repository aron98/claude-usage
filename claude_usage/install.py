"""Put the status line into Claude Code's settings.json, and take it out again."""
import hashlib
import json
import os
import re
import shlex
import shutil
import stat
import sys
import time

from . import __version__, paths


class InstallError(Exception):
    pass


class Layout:
    def __init__(self, config_dir, bin_dir):
        config_dir = os.path.abspath(config_dir)
        self.settings = os.path.join(config_dir, "settings.json")
        self.data = paths.data_dir(config_dir)
        self.app = os.path.join(self.data, "app")
        self.launcher = os.path.join(self.app, "bin", "claude-usage")
        self.manifest = os.path.join(self.data, "install.json")
        self.backups = os.path.join(self.data, "backups")
        self.link = os.path.join(os.path.abspath(bin_dir), "claude-usage") if bin_dir else None
        self.skill = os.path.join(self.app, "skills", "claude-usage")
        self.skill_link = os.path.join(config_dir, "skills", "claude-usage")


# --- settings.json -------------------------------------------------------------------


def _read_settings(path):
    """Return (raw bytes or None, parsed object)."""
    try:
        with open(path, "rb") as handle:
            raw = handle.read()
    except FileNotFoundError:
        return None, {}
    if not raw.strip():
        return raw, {}
    try:
        settings = json.loads(raw)
    except ValueError as error:
        raise InstallError("%s is not valid JSON, nothing was changed: %s" % (path, error))
    if not isinstance(settings, dict):
        raise InstallError("%s is not a JSON object, nothing was changed" % path)
    return raw, settings


def _format_settings(settings, raw):
    text = (raw or b"").decode("utf-8")
    indent = re.search(r"^\{\r?\n([ \t]+)", text)
    ending = "\n" if raw is None or text.endswith("\n") else ""
    body = json.dumps(settings, indent=indent[1] if indent else 2, ensure_ascii=False)
    return (body + ending).encode("utf-8")


def _write(path, raw, mode=0o600):
    """Replace a file atomically. Keeps its permissions, and a symlink stays a symlink."""
    path = os.path.realpath(path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if os.path.exists(path):
        mode = stat.S_IMODE(os.stat(path).st_mode)
    temporary = "%s.claude-usage-tmp-%d" % (path, os.getpid())
    try:
        with open(os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, mode), "wb") as handle:
            handle.write(raw)
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(temporary, mode)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def _back_up(layout, raw):
    os.makedirs(layout.backups, mode=0o700, exist_ok=True)
    name = time.strftime("settings-%Y%m%d-%H%M%S")
    path, count = os.path.join(layout.backups, name + ".json"), 1
    while os.path.exists(path):
        count += 1
        path = os.path.join(layout.backups, "%s-%d.json" % (name, count))
    _write(path, raw)
    return path


def _unchanged_since(layout, raw):
    if _read_settings(layout.settings)[0] != raw:
        raise InstallError("%s changed in the meantime, nothing was done" % layout.settings)


def _digest(raw):
    return hashlib.sha256(raw).hexdigest()


def _is_ours(status_line, layout):
    command = status_line.get("command") if isinstance(status_line, dict) else None
    return isinstance(command, str) and shlex.quote(layout.launcher) in command


def _read_manifest(layout):
    try:
        with open(layout.manifest, encoding="utf-8") as handle:
            manifest = json.load(handle)
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as error:
        raise InstallError("cannot read the install record %s: %s" % (layout.manifest, error))
    if not isinstance(manifest, dict):
        raise InstallError("the install record %s is damaged" % layout.manifest)
    return manifest


# --- the steps -----------------------------------------------------------------------


def _python():
    # The name on PATH outlives an upgrade; sys.executable can be a versioned path.
    return shutil.which("python3") or sys.executable


def _copy_app(layout):
    if os.path.realpath(paths.APP_ROOT) == os.path.realpath(layout.app):
        return
    fresh = layout.app + ".new"
    shutil.rmtree(fresh, ignore_errors=True)
    os.makedirs(os.path.join(fresh, "bin"), mode=0o700)
    source = os.path.join(paths.APP_ROOT, "bin", "claude-usage")
    shutil.copy2(source, os.path.join(fresh, "bin", "claude-usage"))
    for folder in ("claude_usage", "skills"):
        shutil.copytree(
            os.path.join(paths.APP_ROOT, folder),
            os.path.join(fresh, folder),
            ignore=shutil.ignore_patterns("__pycache__"),
        )
    shutil.rmtree(layout.app, ignore_errors=True)
    os.rename(fresh, layout.app)


def _links_to(link, target):
    return bool(link) and os.path.islink(link) and os.readlink(link) == target


def _free_link(link, target):
    """The link if it can be made or is ours already. Something else there is never replaced."""
    if link and os.path.lexists(link) and not _links_to(link, target):
        print("Note: %s already exists and stays as it is." % link)
        return None
    return link


def _make_link(link, target):
    if link and not os.path.lexists(link):
        os.makedirs(os.path.dirname(link), exist_ok=True)
        os.symlink(target, link)


def _show(value):
    return "(none)" if value is None else json.dumps(value, indent=2, ensure_ascii=False)


def _indented(text):
    return "\n".join("    " + line for line in text.splitlines())


def _confirmed(question, assume_yes):
    if assume_yes:
        return True
    try:
        return input(question + " [y/N] ").strip().lower() in ("y", "yes")
    except EOFError:
        print()
        return False


def install(
    config_dir, bin_dir, refresh_interval, interval_given, assume_yes, dry_run, with_skill=True
):
    """Return True if installed, False if declined or a dry run."""
    layout = Layout(config_dir, bin_dir)
    raw, settings = _read_settings(layout.settings)
    manifest = _read_manifest(layout)
    current = settings.get("statusLine")
    again = _is_ours(current, layout)
    if again and manifest is None:
        raise InstallError(
            "the status line is already claude-usage, but %s is missing, so the original "
            "is unknown. Remove statusLine from %s and install again."
            % (layout.manifest, layout.settings)
        )
    original = manifest.get("original_status_line") if again else current

    status_line = dict(current) if isinstance(current, dict) else {}
    status_line["type"] = "command"
    status_line["command"] = "%s -IS %s statusline" % (
        shlex.quote(_python()),
        shlex.quote(layout.launcher),
    )
    if interval_given or "refreshInterval" not in status_line:
        status_line["refreshInterval"] = refresh_interval
    updated = dict(settings, statusLine=status_line)

    link = _free_link(layout.link, layout.launcher)
    skill_link = _free_link(layout.skill_link, layout.skill) if with_skill else None

    print("Change to %s, only the key statusLine:" % layout.settings)
    print("  before:\n%s" % _indented(_show(current)))
    print("  after:\n%s" % _indented(_show(status_line)))
    if original is not None:
        print("Your existing status line keeps running and shows above the usage line.")
    print("Files:")
    print("  program and data:  %s" % layout.data)
    if raw is not None:
        print("  settings backup:   in %s" % layout.backups)
    if link:
        print("  command:           %s (link to the program)" % link)
    if skill_link:
        print("  skill for agents:  %s (link to the program)" % skill_link)
    if settings.get("disableAllHooks") is True:
        print("Warning: disableAllHooks is on in these settings. It also turns status lines off.")
    if dry_run:
        print("Dry run: nothing was changed.")
        return False
    if not _confirmed("Install?", assume_yes):
        print("Nothing was changed.")
        return False
    _unchanged_since(layout, raw)

    os.makedirs(layout.data, mode=0o700, exist_ok=True)
    backup = _back_up(layout, raw) if raw is not None else None
    if again:
        first_backup, had_settings = manifest.get("backup"), manifest.get("had_settings")
    else:
        first_backup, had_settings = backup, raw is not None
    old_link = manifest.get("link") if manifest else None
    new_raw = _format_settings(updated, raw)
    # A byte-for-byte restore is only right if nothing else changed since the first install.
    untouched = not again or manifest.get("settings_digest") == _digest(raw)
    _copy_app(layout)
    record = {
        "version": __version__,
        "original_status_line": original,
        "had_settings": had_settings,
        "backup": first_backup,
        "settings_digest": _digest(new_raw) if untouched else None,
        "link": link or old_link,
    }
    # Written before the settings, so the wrapped command is known from the first run on.
    _write(layout.manifest, json.dumps(record, indent=2).encode("utf-8"))
    _write(layout.settings, new_raw)
    _make_link(link, layout.launcher)
    _make_link(skill_link, layout.skill)
    print("Installed. Open sessions pick it up on their own.")
    if backup:
        print("Backup: %s" % backup)
    if link and os.path.dirname(link) not in os.environ.get("PATH", "").split(os.pathsep):
        print("Note: %s is not on your PATH." % os.path.dirname(link))
    return True


def _restored(layout, manifest, raw, settings):
    """The settings bytes to go back to, or None for "there was no file"."""
    if manifest.get("settings_digest") == _digest(raw):
        if not manifest.get("had_settings"):
            return None
        try:
            with open(manifest["backup"], "rb") as handle:
                return handle.read()
        except (OSError, TypeError):
            pass
    settings = dict(settings)
    if manifest.get("original_status_line") is None:
        settings.pop("statusLine", None)
    else:
        settings["statusLine"] = manifest["original_status_line"]
    return _format_settings(settings, raw)


def uninstall(config_dir, assume_yes, dry_run):
    """Return True if uninstalled, False if declined or a dry run."""
    layout = Layout(config_dir, None)
    manifest = _read_manifest(layout)
    if manifest is None:
        raise InstallError("claude-usage is not installed in %s" % os.path.dirname(layout.data))
    raw, settings = _read_settings(layout.settings)
    current = settings.get("statusLine")
    ours = _is_ours(current, layout)
    links = [
        link
        for link, target in ((manifest.get("link"), layout.launcher), (layout.skill_link, layout.skill))
        if _links_to(link, target)
    ]
    if ours:
        print("Change to %s, only the key statusLine:" % layout.settings)
        print("  before:\n%s" % _indented(_show(current)))
        print("  after:\n%s" % _indented(_show(manifest.get("original_status_line"))))
    else:
        print("The status line in %s is not claude-usage. It stays as it is." % layout.settings)
    print("Removed: the program and its data in %s (backups stay)" % layout.data)
    for link in links:
        print("Removed: %s" % link)
    if dry_run:
        print("Dry run: nothing was changed.")
        return False
    if not _confirmed("Uninstall?", assume_yes):
        print("Nothing was changed.")
        return False
    _unchanged_since(layout, raw)

    if ours:
        restored = _restored(layout, manifest, raw, settings)
        print("Backup: %s" % _back_up(layout, raw))
        if restored is None:
            os.unlink(layout.settings)
        else:
            _write(layout.settings, restored)
    for link in links:
        os.unlink(link)
    shutil.rmtree(layout.app, ignore_errors=True)
    for name in ("install.json", "state.json", "state.json.tmp", "state.json.lock", "state.json.corrupt"):
        try:
            os.unlink(os.path.join(layout.data, name))
        except FileNotFoundError:
            pass
    print("Uninstalled.")
    return True
