"""python3 -m unittest discover tests"""
import os
import sys
import unittest

sys.dont_write_bytecode = True
HERE = os.path.dirname(__file__)
for app in os.listdir(os.path.join(HERE, "..")):
    if os.path.exists(os.path.join(HERE, "..", app, "dreamer_theme.py")):
        sys.path.insert(0, os.path.join(HERE, "..", app))
import dreamer_theme as t  # noqa: E402


def sw(kind, rgb):
    return "\x1b[%d;2;%d;%d;%dm" % ((kind,) + rgb)


NORMAL = [(50, 52, 74), (247, 118, 142), (158, 206, 106), (224, 175, 104),
          (122, 162, 247), (173, 142, 230), (68, 157, 171), (120, 124, 153)]
LINE = ("* tokyo-night            dark  " + sw(48, (26, 27, 38)) + " "
        + "".join(sw(38, c) + "●" for c in NORMAL) + sw(38, (169, 177, 214)) + " Aa \x1b[0m Tokyo Night\r")
OTHER = "  dracula                dark  " + sw(48, (40, 42, 54)) + " Aa \x1b[0m Dracula"


class Theme(unittest.TestCase):
    def test_the_marked_theme_and_its_swatch(self):
        got = t.parse(OTHER + "\n" + LINE + "\n")
        self.assertEqual((got["name"], got["scheme"]), ("tokyo-night", "dark"))
        self.assertEqual(got["colours"]["background"], "#1a1b26")
        self.assertEqual(got["colours"]["foreground"], "#a9b1d6")
        self.assertEqual(got["colours"]["red"], "#f7768e")
        self.assertEqual(got["colours"]["white"], "#787c99")

    def test_no_swatch_when_not_written_to_a_terminal(self):
        self.assertIsNone(t.parse("* tokyo-night            dark   Tokyo Night\n"))

    def test_the_palette_shades_lie_between_background_and_foreground(self):
        p = t.palette(t.parse(LINE))
        self.assertEqual((p["bg"], p["fg"], p["accent"]), ("#1a1b26", "#a9b1d6", "#7aa2f7"))
        self.assertEqual(t.mix("#000000", "#ffffff", 0.5), "#808080")
        self.assertEqual(t.mix(p["bg"], p["fg"], 0), p["bg"])


if __name__ == "__main__":
    unittest.main()
