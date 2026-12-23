import os
import plistlib
import tempfile
import unittest

from unwrap_launchd_agents import build, unwrap

HM = "/bin/wait4path /nix/store && exec "


def sh(script: str) -> list[str]:
    return ["/bin/sh", "-c", script]


class Unwrap(unittest.TestCase):
    def test_home_manager_wrapper(self) -> None:
        self.assertEqual(unwrap(sh(HM + "/nix/store/a/bin/foo --x 'a b;$c'")), ["/nix/store/a/bin/foo", "--x", "a b;$c"])

    def test_wrapper_inside_a_wrapper(self) -> None:
        inner = "/bin/wait4path /nix/store/a/bin/foo && /bin/wait4path /nix/store/b && exec /nix/store/a/bin/foo run"
        self.assertEqual(unwrap(sh(f"{HM}/bin/sh -c '{inner}'")), ["/nix/store/a/bin/foo", "run"])

    def test_keeps_an_argument_that_is_a_script(self) -> None:
        self.assertEqual(unwrap(sh(HM + "/x/timeout 5s /bin/sh -c 'a && b; exit $?'")), ["/x/timeout", "5s", "/bin/sh", "-c", "a && b; exit $?"])

    def test_leaves_alone_what_needs_a_shell(self) -> None:
        for script in ("export A=1 && exec /x/foo", HM + "/x/foo $HOME", HM + "/x/foo > /tmp/log", HM + "/x/foo && /x/bar", HM + '/x/foo "$A"', "/bin/wait4path /Volumes/x && exec /x/foo"):
            with self.subTest(script):
                self.assertEqual(unwrap(sh(script)), sh(script))

    def test_unwrapped_is_unchanged(self) -> None:
        self.assertEqual(unwrap(["/x/foo", "-c", "a"]), ["/x/foo", "-c", "a"])


class Build(unittest.TestCase):
    def run_build(self, script: str) -> tuple[int, dict[str, object]]:
        with tempfile.TemporaryDirectory() as tmp:
            src, dst = os.path.join(tmp, "src"), os.path.join(tmp, "dst")
            os.mkdir(src)
            with open(os.path.join(src, "a.plist"), "wb") as f:
                plistlib.dump({"Label": "a", "KeepAlive": True, "ProgramArguments": sh(script)}, f)
            status = build(src, dst)
            with open(os.path.join(dst, "a.plist"), "rb") as f:
                return status, plistlib.load(f)

    def test_writes_the_program_and_keeps_the_rest(self) -> None:
        self.assertEqual(self.run_build(HM + "/x/foo"), (0, {"Label": "a", "KeepAlive": True, "ProgramArguments": ["/x/foo"]}))

    def test_refuses_an_agent_named_after_a_shell(self) -> None:
        self.assertEqual(self.run_build(HM + "/bin/sh -c 'a; b'")[0], 1)


if __name__ == "__main__":
    unittest.main()
