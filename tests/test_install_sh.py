import os
import pty
import select
import shutil
import subprocess
import tarfile
import time
import unittest

from helpers import ROOT, ToolTest


@unittest.skipUnless(shutil.which("curl"), "needs curl")
class OneLineInstall(ToolTest):
    def setUp(self):
        super().setUp()
        archive = os.path.join(self.home, "main.tar.gz")
        with tarfile.open(archive, "w:gz") as tar:
            for name in ("bin", "claude_usage", "skills"):
                tar.add(os.path.join(ROOT, name), "claude-usage-main/" + name)
        self.temporary = os.path.join(self.home, "tmp")
        os.mkdir(self.temporary)
        self.env.update(CLAUDE_USAGE_ARCHIVE="file://" + archive, TMPDIR=self.temporary)
        self.settings = os.path.join(self.config_dir, "settings.json")
        with open(os.path.join(ROOT, "install.sh"), "rb") as handle:
            self.script = handle.read()

    def pipe(self, *args, shell="bash", script=None):
        """`cat install.sh | bash -s -- args`, in a session without a terminal."""
        result = subprocess.run(
            [shell, "-s", "--", *args], input=script or self.script, env=self.env,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True, timeout=30,
        )  # fmt: skip
        self.assertEqual(os.listdir(self.temporary), [])
        return result.returncode, result.stdout.decode()

    def answer(self, text):
        """The same on a terminal, answering the question."""
        path = os.path.join(ROOT, "install.sh")
        pid, terminal = pty.fork()
        if pid == 0:
            os.execvpe("sh", ["sh", "-c", 'cat "$0" | bash', path], self.env)
        output, deadline, answered = b"", time.time() + 20, False
        while time.time() < deadline:
            if select.select([terminal], [], [], 0.2)[0]:
                try:
                    chunk = os.read(terminal, 4096)
                except OSError:
                    break
                if not chunk:
                    break
                output += chunk
            if b"[y/N]" in output and not answered:
                os.write(terminal, text)
                answered = True
        self.assertTrue(answered, output)
        os.close(terminal)
        return os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1])

    def test_yes(self):
        for shell in ("bash", "sh"):
            code, output = self.pipe("--yes", shell=shell)
            self.assertEqual(code, 0, output)
        command = os.path.join(self.home, ".local", "bin", "claude-usage")
        # The download is gone, so this also shows that the installed copy stands alone.
        self.assertEqual(subprocess.run([command, "--version"], env=self.env).returncode, 0)

    def test_dry_run(self):
        code, output = self.pipe("--dry-run")
        self.assertEqual(code, 0, output)
        self.assertFalse(os.path.exists(self.config_dir))

    def test_without_a_terminal_it_does_not_install(self):
        code, output = self.pipe()
        self.assertEqual(code, 1)
        self.assertIn("--yes", output)
        self.assertFalse(os.path.exists(self.settings))

    def test_asks_on_the_terminal(self):
        self.assertEqual(self.answer(b"n\n"), 1)
        self.assertFalse(os.path.exists(self.settings))
        self.assertEqual(self.answer(b"y\n"), 0)
        self.assertTrue(os.path.exists(self.settings))

    def test_failed_download(self):
        self.env["CLAUDE_USAGE_ARCHIVE"] = "file:///does/not/exist"
        code, output = self.pipe("--yes")
        self.assertEqual(code, 1)
        self.assertIn("cannot download", output)

    def test_script_that_breaks_off_does_nothing(self):
        for end in (self.script.index(b'main "$@"'), len(self.script) // 2):
            self.pipe("--yes", script=self.script[:end])
            self.assertFalse(os.path.exists(self.config_dir))


if __name__ == "__main__":
    unittest.main()
