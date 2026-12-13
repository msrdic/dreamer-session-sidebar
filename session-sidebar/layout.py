"""Keeps the sidebar's column as it should be in every window.

Dreamer puts a pin back to its size after a window is resized, but not a
pin you moved, and two pins on one side stand next to each other. So the
sidebar keeps its own column: SIDEBAR_COLUMNS wide in every window, with
any other pin of the left side (the Agent Relay) stacked below it,
BELOW_ROWS high.

fixes() only decides; sidebar.py carries the changes out.
"""

SIDEBAR_PIN = "msrdic-session-sidebar"
SIDEBAR_COLUMNS = 34  # as `size: 34` in dreamer.yaml
BELOW_ROWS = 12


def fixes(topology):
    """What to change, window by window: ("stack", pin pane, sidebar pane)
    puts a pin standing beside the sidebar below it; ("resize", pane,
    width, height) sets a size (None: leave it)."""
    out = []
    panes = topology.get("panes") or []
    for w in topology.get("windows") or []:
        if w.get("zoomed"):
            continue  # a zoomed window shows one pane: leave it alone
        mine = [p for p in panes if p.get("window") == w["id"]]
        bar = next((p for p in mine if p.get("pin") == SIDEBAR_PIN), None)
        if not bar:
            continue
        others = [p for p in mine if p.get("pin") and p is not bar]
        same_rows = lambda p: p.get("top") == bar.get("top") and p.get("height") == bar.get("height")
        # Another left pin beside the sidebar, on either side of it (Dreamer
        # puts a new window's later pin at the edge): below the sidebar.
        beside = [p for p in others if same_rows(p) and (
            (bar.get("left") == 0 and p.get("left") == bar["width"] + 1)
            or (p.get("left") == 0 and bar.get("left") == p["width"] + 1))]
        if beside:
            out.append(("stack", beside[0]["id"], bar["id"]))
            continue  # sizes next time, from the new layout
        if bar.get("left") != 0:
            continue  # you moved the sidebar: yours
        if bar["width"] != SIDEBAR_COLUMNS and w.get("width", 0) > SIDEBAR_COLUMNS + 20:
            out.append(("resize", bar["id"], SIDEBAR_COLUMNS, None))
        below = [p for p in others if p.get("left") == 0 and p.get("top", 0) > bar.get("top", 0)]
        if len(below) == 1 and below[0].get("height") != BELOW_ROWS \
                and w.get("height", 0) > BELOW_ROWS + 10:
            out.append(("resize", below[0]["id"], None, BELOW_ROWS))
    return out
