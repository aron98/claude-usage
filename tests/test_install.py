import glob
import json
import os
import subprocess
import unittest

from helpers import ToolTest, payload

SETTINGS = {"model": "opus", "env": {"NAME": "zoë"}, "hooks": {"Stop": []}}


class Install(ToolTest):
    def setUp(self):
        super().setUp()
        os.makedirs(self.config_dir)
        self.settings = os.path.join(self.config_dir, "settings.json")
        self.link = os.path.join(self.home, ".local", "bin", "claude-usage")

    def put(self, data):
        with open(self.settings, "w", encoding="utf-8") as handle:
            handle.write(data if isinstance(data, str) else json.dumps(data, indent=4))
        os.chmod(self.settings, 0o640)
        return self.raw()

    def raw(self):
        with open(self.settings, "rb") as handle:
            return handle.read()

    def get(self):
        return json.loads(self.raw())

    def do(self, *args, code=0, stdin="", env=None):
        result = self.run_tool(*args, stdin=stdin, env=env)
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        return result.stdout + result.stderr

    def run_status_line(self, data):
        """Run the configured command the way Claude Code does."""
        result = subprocess.run(
            ["/bin/sh", "-c", self.get()["statusLine"]["command"]],
            input=json.dumps(data), capture_output=True, text=True, env=self.env, timeout=30,
        )  # fmt: skip
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def test_without_a_status_line(self):
        before = self.put(SETTINGS)
        self.do("install", "--yes")
        after = self.get()
        self.assertEqual(after.pop("statusLine")["refreshInterval"], 10)
        self.assertEqual(after, SETTINGS)
        self.assertIn("zoë".encode(), self.raw())
        self.assertEqual(os.stat(self.settings).st_mode & 0o777, 0o640)
        backups = glob.glob(os.path.join(self.config_dir, "claude-usage", "backups", "*"))
        self.assertEqual(len(backups), 1)
        with open(backups[0], "rb") as handle:
            self.assertEqual(handle.read(), before)

        line = self.run_status_line(payload(five=(12, self.now + 60)))
        self.assertIn("5h 12%", line)
        linked = subprocess.run([self.link], capture_output=True, text=True, env=self.env)
        self.assertIn("5h: 12%", linked.stdout)

        self.do("uninstall", "--yes")
        self.assertEqual(self.raw(), before)
        self.assertFalse(os.path.lexists(self.link))
        left = os.listdir(os.path.join(self.config_dir, "claude-usage"))
        self.assertEqual(left, ["backups"])

    def test_wraps_an_existing_status_line(self):
        old = {"type": "command", "command": "grep -c a5; echo two", "padding": 2,
               "refreshInterval": 60}  # fmt: skip
        before = self.put(dict(SETTINGS, statusLine=old))
        self.do("install", "--yes")
        new = self.get()["statusLine"]
        self.assertEqual((new["padding"], new["refreshInterval"]), (2, 60))
        self.assertNotEqual(new["command"], old["command"])
        lines = self.run_status_line(payload("a5", five=(12, self.now + 60))).split("\n")
        self.assertEqual(lines[:2], ["1", "two"])
        self.assertIn("5h 12%", lines[2])
        self.write_config({"statusline": {"show": False}})
        self.assertEqual(self.run_status_line(payload("a5")), "1\ntwo")
        self.do("uninstall", "--yes")
        self.assertEqual(self.raw(), before)

    def test_failing_wrapped_command_shows_only_the_usage(self):
        self.put({"statusLine": {"type": "command", "command": "echo partial; exit 3"}})
        self.do("install", "--yes")
        line = self.run_status_line(payload(five=(12, self.now + 60)))
        self.assertIn("5h 12%", line)
        self.assertNotIn("partial", line)

    def test_no_settings_file(self):
        self.do("install", "--yes")
        self.assertEqual(list(self.get()), ["statusLine"])
        self.do("uninstall", "--yes")
        self.assertFalse(os.path.exists(self.settings))

    def test_uninstall_keeps_changes_made_since(self):
        old = {"type": "command", "command": "echo old"}
        self.put(dict(SETTINGS, statusLine=old))
        self.do("install", "--yes")
        self.put(dict(self.get(), theme="dark"))
        self.do("uninstall", "--yes")
        self.assertEqual(self.get(), dict(SETTINGS, statusLine=old, theme="dark"))

    def test_uninstall_leaves_a_foreign_status_line(self):
        self.put(SETTINGS)
        self.do("install", "--yes")
        foreign = self.put(dict(SETTINGS, statusLine={"type": "command", "command": "mine"}))
        self.do("uninstall", "--yes")
        self.assertEqual(self.raw(), foreign)

    def test_installing_twice_does_not_wrap_itself(self):
        before = self.put({"statusLine": {"type": "command", "command": "echo old"}})
        self.do("install", "--yes")
        self.do("install", "--yes", "--refresh-interval", "5")
        self.assertEqual(self.get()["statusLine"]["refreshInterval"], 5)
        self.assertEqual(self.run_status_line(payload()).count("old"), 1)
        self.do("uninstall", "--yes")
        self.assertEqual(self.raw(), before)

    def test_asks_first(self):
        before = self.put(dict(SETTINGS, env={"API_KEY": "secret"}))
        for answer in ("", "\n", "n\n"):
            text = self.do("install", code=1, stdin=answer)
            self.assertIn("statusLine", text)
            self.assertNotIn("secret", text)
        self.do("install", "--dry-run")
        self.assertEqual(self.raw(), before)
        self.assertEqual(os.listdir(self.config_dir), ["settings.json"])
        self.do("install", stdin="y\n")
        self.do("uninstall", stdin="n\n", code=1)
        self.do("uninstall", "--dry-run")
        self.assertIn("statusLine", self.get())

    def test_broken_settings_are_left_alone(self):
        for text in ("{broken", "[]"):
            before = self.put(text)
            self.do("install", "--yes", code=1)
            self.assertEqual(self.raw(), before)

    def test_symlinked_settings_stay_a_symlink(self):
        target = os.path.join(self.home, "dotfiles.json")
        with open(target, "w") as handle:
            json.dump(SETTINGS, handle)
        os.symlink(target, self.settings)
        self.do("install", "--yes")
        self.assertTrue(os.path.islink(self.settings))
        self.assertIn("statusLine", self.get())
        self.do("uninstall", "--yes")
        self.assertTrue(os.path.islink(self.settings))
        self.assertEqual(self.get(), SETTINGS)

    def test_claude_config_dir_with_a_space(self):
        other = os.path.join(self.home, "my work")
        env = {"CLAUDE_CONFIG_DIR": other}
        self.do("install", "--yes", env=env)
        self.assertFalse(os.path.exists(self.settings))
        self.settings = os.path.join(other, "settings.json")
        self.env.update(env)
        self.assertIn("5h 12%", self.run_status_line(payload(five=(12, self.now + 60))))

    def test_foreign_command_on_the_path_is_kept(self):
        os.makedirs(os.path.dirname(self.link))
        with open(self.link, "w") as handle:
            handle.write("other tool")
        self.assertIn("already exists", self.do("install", "--yes"))
        self.do("uninstall", "--yes")
        with open(self.link) as handle:
            self.assertEqual(handle.read(), "other tool")

    def test_skill(self):
        skill = os.path.join(self.config_dir, "skills", "claude-usage")
        self.do("install", "--yes", "--no-skill")
        self.assertFalse(os.path.lexists(skill))
        self.do("install", "--yes")
        with open(os.path.join(skill, "SKILL.md"), encoding="utf-8") as handle:
            self.assertTrue(handle.read().startswith("---\nname: claude-usage\n"))
        self.do("uninstall", "--yes")
        self.assertFalse(os.path.lexists(skill))

    def test_existing_skill_of_that_name_is_kept(self):
        skill = os.path.join(self.config_dir, "skills", "claude-usage")
        os.makedirs(skill)
        self.assertIn("already exists", self.do("install", "--yes"))
        self.do("uninstall", "--yes")
        self.assertTrue(os.path.isdir(skill))

    def test_uninstall_without_install(self):
        self.do("uninstall", "--yes", code=1)


if __name__ == "__main__":
    unittest.main()
