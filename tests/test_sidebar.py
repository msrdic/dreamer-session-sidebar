"""python3 -m unittest discover tests"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "session-sidebar"))
sys.dont_write_bytecode = True
from sidebar import allowed  # noqa: E402


def act(kind):
    return {"action": {"kind": kind}}


class Allowed(unittest.TestCase):
    def test_reads(self):
        for m in ("tmux.topology", "terminal.list", "agents.notifications", "hosts.list"):
            self.assertTrue(allowed(m, {}))

    def test_selecting(self):
        self.assertTrue(allowed("actions.submit", act({"select_window": {"window": 3}})))
        self.assertTrue(allowed("actions.submit", act({"select_pane": {"pane": 3}})))

    def test_nothing_else(self):
        self.assertFalse(allowed("actions.submit", act({"kill_pane": {"pane": 3}})))
        self.assertFalse(allowed("actions.submit", act({"send_input": {"pane": 3}})))
        self.assertFalse(allowed("actions.submit", act({"select_pane": {}, "kill_pane": {}})))
        self.assertFalse(allowed("actions.submit", {}))
        self.assertFalse(allowed("terminal.input", {}))
        self.assertFalse(allowed(None, {}))


if __name__ == "__main__":
    unittest.main()
