"""python3 -m unittest discover tests"""
import json
import os
import sys
import unittest

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "session-sidebar"))
import sidebar  # noqa: E402


class Helpers(unittest.TestCase):
    def test_window_key_survives_a_restart(self):
        self.assertEqual(json.loads(sidebar.window_key("Mac", "orbz")), ["This machine", "Mac", "orbz"])

    def test_folder_is_the_active_panes_last_name(self):
        terms = [
            {"pane": 1, "command": "zsh", "cwd": "file://host/Users/u/code/my%20orbz"},
            {"pane": 2, "command": "dreamer-termapp", "cwd": "file://host/elsewhere"},
        ]
        self.assertEqual(sidebar.folder_of(terms, 1), "my orbz")
        self.assertEqual(sidebar.folder_of(terms, 2), "my orbz", "never an app pane's")
        self.assertEqual(sidebar.folder_of([], 1), "")

    def test_without_dreamers_folder_the_process_folder(self):
        terms = [{"pane": 7, "command": "2.1.346"}]
        self.assertEqual(sidebar.folder_of(terms, 7, {7: os.getpid()}),
                         os.path.basename(os.getcwd()) or "/")
        self.assertEqual(sidebar.folder_of(terms, 7), "", "no process id, no folder")


if __name__ == "__main__":
    unittest.main()
