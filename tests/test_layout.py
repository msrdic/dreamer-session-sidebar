"""python3 -m unittest discover tests"""
import os
import sys
import unittest

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "session-sidebar"))
import layout  # noqa: E402

BAR = layout.SIDEBAR_PIN


def window(*panes, width=210, height=63, zoomed=False):
    return {"windows": [{"id": 1, "width": width, "height": height, "zoomed": zoomed}],
            "panes": [dict(p, window=1) for p in panes]}


def pane(id, left, top, width, height, pin=None):
    return {"id": id, "left": left, "top": top, "width": width, "height": height, "pin": pin}


class Layout(unittest.TestCase):
    def test_as_it_should_be(self):
        t = window(pane(10, 0, 0, 34, 50, BAR), pane(11, 0, 51, 34, 12, "msrdic-agent-relay"),
                   pane(12, 35, 0, 175, 63))
        self.assertEqual(layout.fixes(t), [])

    def test_a_resized_window_gets_its_sizes_back(self):
        t = window(pane(10, 0, 0, 23, 47, BAR), pane(11, 0, 48, 23, 15, "msrdic-agent-relay"),
                   pane(12, 24, 0, 186, 63))
        self.assertEqual(layout.fixes(t), [("resize", 10, 34, None), ("resize", 11, None, 12)])

    def test_a_new_windows_relay_goes_below(self):
        t = window(pane(10, 0, 0, 34, 63, BAR), pane(11, 35, 0, 34, 63, "msrdic-agent-relay"),
                   pane(12, 70, 0, 140, 63))
        self.assertEqual(layout.fixes(t), [("stack", 11, 10)])

    def test_a_relay_at_the_edge_goes_below_too(self):
        t = window(pane(85, 0, 0, 34, 24, "msrdic-agent-relay"), pane(84, 35, 0, 19, 24, BAR),
                   pane(83, 55, 0, 25, 24), width=80, height=24)
        self.assertEqual(layout.fixes(t), [("stack", 85, 84)])

    def test_your_own_panes_are_never_moved(self):
        t = window(pane(10, 0, 0, 34, 63, BAR), pane(12, 35, 0, 175, 63))
        self.assertEqual(layout.fixes(t), [])

    def test_left_alone(self):
        zoomed = window(pane(10, 0, 0, 20, 63, BAR), pane(12, 21, 0, 189, 63), zoomed=True)
        self.assertEqual(layout.fixes(zoomed), [], "a zoomed window")
        moved = window(pane(12, 0, 0, 100, 63), pane(10, 101, 0, 20, 63, BAR))
        self.assertEqual(layout.fixes(moved), [], "a sidebar you moved")
        small = window(pane(10, 0, 0, 20, 30, BAR), pane(12, 21, 0, 29, 30), width=50, height=30)
        self.assertEqual(layout.fixes(small), [], "a window too small for 34 columns")
        self.assertEqual(layout.fixes({}), [])


if __name__ == "__main__":
    unittest.main()
