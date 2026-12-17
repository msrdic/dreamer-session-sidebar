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



class Focus(unittest.TestCase):
    TERMS = [{"pane": 1, "command": "dreamer-termapp", "title": ""},
             {"pane": 2, "command": "zsh", "title": ""},
             {"pane": 3, "command": "2.1.346", "title": "✳ Slicer"}]
    AREAS = {1: 34 * 50, 2: 175 * 63, 3: 100 * 63}

    def test_the_sidebar_being_active_gives_the_keys_to_the_agent(self):
        self.assertEqual(sidebar.focus_pane(self.TERMS, 1, self.AREAS), 3)

    def test_an_active_terminal_keeps_them(self):
        self.assertEqual(sidebar.focus_pane(self.TERMS, 2, self.AREAS), 2)

    def test_with_no_agent_the_largest_terminal(self):
        self.assertEqual(sidebar.focus_pane(self.TERMS[:2], 1, self.AREAS), 2)

    def test_a_window_of_apps_only_has_none(self):
        self.assertIsNone(sidebar.focus_pane(self.TERMS[:1], 1, self.AREAS))


class Columns(unittest.TestCase):
    def test_the_width_most_sidebar_panes_have(self):
        panes = [{"pin": "msrdic-session-sidebar", "width": w} for w in (34, 34, 40)]
        panes += [{"pin": None, "width": 120}, {"pin": "msrdic-agent-relay", "width": 34}]
        self.assertEqual(sidebar.bar_columns({"panes": panes}), 34)
        self.assertIsNone(sidebar.bar_columns({"panes": []}))


class Prefs(unittest.TestCase):
    def fresh(self):
        return {"pinned": [], "colours": {}}

    def test_pin_unpin_and_order(self):
        p = self.fresh()
        for k in ("a", "b", "c"):
            sidebar.change_prefs(p, {"op": "pin", "key": k})
        sidebar.change_prefs(p, {"op": "pin", "key": "a"})
        self.assertEqual(p["pinned"], ["a", "b", "c"], "pinning twice keeps one")
        sidebar.change_prefs(p, {"op": "up", "key": "c"})
        self.assertEqual(p["pinned"], ["a", "c", "b"])
        sidebar.change_prefs(p, {"op": "up", "key": "a"})
        self.assertEqual(p["pinned"], ["a", "c", "b"], "the first stays first")
        sidebar.change_prefs(p, {"op": "unpin", "key": "c"})
        self.assertEqual(p["pinned"], ["a", "b"])

    def test_colours(self):
        p = self.fresh()
        sidebar.change_prefs(p, {"op": "colour", "key": "a", "colour": 3})
        self.assertEqual(p["colours"], {"a": 3})
        sidebar.change_prefs(p, {"op": "colour", "key": "a", "colour": None})
        self.assertEqual(p["colours"], {})
        with self.assertRaises(ValueError):
            sidebar.change_prefs(p, {"op": "colour", "key": "a", "colour": "red"})

    def test_import_adds_what_a_page_kept(self):
        p = {"pinned": ["a"], "colours": {"a": 1}}
        sidebar.change_prefs(p, {"op": "import", "pinned": ["b", "a"], "colours": {"a": 5, "b": 2}})
        self.assertEqual(p, {"pinned": ["a", "b"], "colours": {"a": 1, "b": 2}})

    def test_nonsense_is_refused(self):
        with self.assertRaises(ValueError):
            sidebar.change_prefs(self.fresh(), {"op": "pin", "key": 7})
        with self.assertRaises(ValueError):
            sidebar.change_prefs(self.fresh(), {"op": "explode", "key": "a"})

    def test_saved_prefs_load_back(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "prefs.json")
            self.assertEqual(sidebar.load_prefs(path), self.fresh())
            with open(path, "w") as f:
                json.dump({"pinned": ["a", 3], "colours": {"a": 2, "b": "x"}}, f)
            self.assertEqual(sidebar.load_prefs(path), {"pinned": ["a"], "colours": {"a": 2}})


if __name__ == "__main__":
    unittest.main()
