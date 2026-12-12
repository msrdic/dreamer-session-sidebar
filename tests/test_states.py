"""python3 -m unittest discover tests"""
import os
import sys
import unittest

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "session-sidebar"))
import states  # noqa: E402
from states import BLOCKED, IDLE, WORKING  # noqa: E402

RULE = "─" * 40
STATUS = "  ~/code/orbz  ◆ Opus  ⬡ 18%"


def claude_screen(*bottom):
    return ["⏺ Done the first part.", ""] + list(bottom)


WAITING = claude_screen(RULE, "❯ ", RULE, STATUS, "  ⏵⏵ auto mode on (shift+tab to cycle)")
WORKING_FOOTER = claude_screen(
    "✻ Reticulating… (42s · ↓ 1.2k tokens)", "", RULE, "❯ ", RULE, STATUS,
    "  ⏵⏵ auto mode on (shift+tab to cycle) · esc to interrupt")
QUESTION = claude_screen(
    RULE, " Which storage should keep the credentials?", "",
    "❯ 1. Workspace-only", "  2. Exempt storage", "  3. Type something else", "",
    "  ↑/↓ to navigate · enter to select · esc to cancel")
PERMISSION = claude_screen(
    RULE, " Bash command", "   rm -rf build", "", " Do you want to proceed?",
    " ❯ 1. Yes", "   2. Yes, and don't ask again for rm commands", "   3. No", "",
    " Esc to cancel · Tab to amend")


class Agents(unittest.TestCase):
    def test_which_agent(self):
        self.assertEqual(states.agent_of("claude"), "claude")
        self.assertEqual(states.agent_of("2.1.346"), "claude")
        self.assertEqual(states.agent_of("node", "✳ Fix the build"), "claude")
        self.assertEqual(states.agent_of("codex"), "codex")
        self.assertEqual(states.agent_of("pi"), "pi")
        self.assertIsNone(states.agent_of("cargo", "build"))
        self.assertIsNone(states.agent_of("-zsh"))


class Claude(unittest.TestCase):
    def state(self, lines, title="✳ Orbz"):
        return states.claude(lines, title)[0]

    def test_waiting_at_its_prompt_is_idle(self):
        self.assertEqual(states.claude(WAITING, "✳ Orbz"), (IDLE, "", True))

    def test_the_interrupt_footer_is_working(self):
        self.assertEqual(self.state(WORKING_FOOTER), WORKING)

    def test_the_activity_line_alone_is_working(self):
        lines = claude_screen("✶ Thinking… (3s)", "", RULE, "❯ ", RULE)
        self.assertEqual(self.state(lines), WORKING)

    def test_a_spinner_title_is_working(self):
        self.assertEqual(self.state(WAITING, "⠐ Orbz"), WORKING)
        self.assertEqual(self.state(WAITING, "◐ Orbz"), WORKING)

    def test_a_question_needs_you(self):
        self.assertEqual(states.claude(QUESTION, "✳ Orbz")[:2], (BLOCKED, "asks you"))

    def test_a_permission_prompt_needs_you(self):
        self.assertEqual(states.claude(PERMISSION, "✳ Orbz")[:2], (BLOCKED, "asks permission"))

    def test_words_typed_into_the_prompt_do_not_count(self):
        lines = claude_screen(RULE, "❯ explain esc to interrupt and enter to select", RULE, STATUS)
        self.assertEqual(self.state(lines), IDLE)

    def test_waiting_for_its_agents_is_working(self):
        lines = claude_screen(
            "⏺ 3 background agents launched (↓ to manage)", "",
            "✻ Waiting for 3 background agents to finish", "", RULE, "❯ ", RULE, STATUS)
        self.assertEqual(states.claude(lines, "✳ Orbz")[:2], (WORKING, "waits for its agents"))

    def test_the_agents_line_counts_only_right_above_the_prompt(self):
        lines = claude_screen(
            "✻ Waiting for 1 background agent to finish", "⏺ All three finished.", "",
            RULE, "❯ ", RULE, STATUS)
        self.assertEqual(self.state(lines), IDLE)
        typed = claude_screen(RULE, "❯ ✻ Waiting for 2 background agents to finish", RULE)
        self.assertEqual(self.state(typed), IDLE)

    def test_a_running_mcp_task_is_working(self):
        lines = claude_screen(
            "✻ Cooked for 2m 3s · 1 MCP task still running", "", RULE, "❯ ", RULE, STATUS)
        self.assertEqual(states.claude(lines, "✳ Orbz")[:2], (WORKING, "MCP task running"))
        wrapped = claude_screen(
            "✻ Cooked for 2m 3s · 2 MCP", "  tasks still running", "", RULE, "❯ ", RULE)
        self.assertEqual(self.state(wrapped), WORKING)
        typed = claude_screen(RULE, "❯ · 1 MCP task still running", RULE)
        self.assertEqual(self.state(typed), IDLE)

    def test_a_rule_with_the_session_name_is_a_rule(self):
        self.assertTrue(states.is_rule("──────── orbz ──"))
        self.assertFalse(states.is_rule("─ a dash"))
        self.assertFalse(states.is_rule("text"))


class Codex(unittest.TestCase):
    def test_working_timer(self):
        lines = ["• Running tests (12s • esc to interrupt)", "", "› "]
        self.assertEqual(states.codex(lines, "")[0], WORKING)

    def test_title_spinner_and_action_required(self):
        self.assertEqual(states.codex(["› "], "⠋ codex")[0], WORKING)
        self.assertEqual(states.codex(["› "], "Action Required")[0], BLOCKED)

    def test_approval(self):
        lines = ["› run it", "  Allow command?", "  Press enter to confirm or esc to cancel"]
        self.assertEqual(states.codex(lines, "codex")[0], BLOCKED)

    def test_idle(self):
        self.assertEqual(states.codex(["• Done.", "", "› "], "codex")[0], IDLE)


def term(command="2.1.346", quiet=60000, title="✳ Orbz"):
    return {"pane": 1, "command": command, "quiet_ms": quiet, "title": title}


class Following(unittest.TestCase):
    def test_finishing_elsewhere_is_done_until_seen(self):
        p = states.Pane()
        states.follow(p, term(), (WORKING, "working", True), False, 1)
        self.assertEqual(states.describe(p), ("working", "working"))
        states.follow(p, term(), (IDLE, "", True), False, 2)
        self.assertEqual(states.describe(p), ("done", "done"))
        self.assertEqual(p.since, 2)
        states.follow(p, term(), (IDLE, "", True), True, 3)
        self.assertEqual(states.describe(p), ("idle", ""))

    def test_finishing_in_front_of_you_is_idle(self):
        p = states.Pane()
        states.follow(p, term(), (WORKING, "working", True), True, 1)
        states.follow(p, term(), (IDLE, "", True), True, 2)
        self.assertEqual(states.describe(p), ("idle", ""))

    def test_an_unshown_idle_is_held_once(self):
        p = states.Pane()
        states.follow(p, term(), (WORKING, "working", True), False, 1)
        states.follow(p, term(), (IDLE, "", False), False, 2)
        self.assertEqual(p.state, WORKING)
        states.follow(p, term(), (WORKING, "working", True), False, 3)
        self.assertEqual(p.state, WORKING, "it was only between steps")
        states.follow(p, term(), (IDLE, "", False), False, 4)
        states.follow(p, term(), (IDLE, "", False), False, 5)
        self.assertEqual(states.describe(p)[0], "done")

    def test_a_question_needs_you_even_in_front_of_you(self):
        p = states.Pane()
        states.follow(p, term(), (BLOCKED, "asks you", True), True, 1)
        self.assertEqual(states.describe(p), ("blocked", "asks you"))
        states.follow(p, term(), (IDLE, "", True), False, 2)
        self.assertEqual(states.describe(p)[0], "done", "answered elsewhere, it then finished")

    def test_a_program_that_ends_elsewhere_is_finished(self):
        p = states.Pane()
        states.follow(p, term("cargo", quiet=10, title=""), None, False, 1)
        self.assertEqual(states.describe(p), ("working", "running cargo"))
        states.follow(p, term("zsh", title=""), None, False, 2)
        self.assertEqual(states.describe(p), ("done", "finished"))

    def test_a_quiet_program_is_idle_not_done(self):
        p = states.Pane()
        states.follow(p, term("vim", quiet=10, title=""), None, False, 1)
        states.follow(p, term("vim", title=""), None, False, 2)
        states.follow(p, term("vim", title=""), None, False, 3)
        self.assertEqual(states.describe(p), ("idle", ""))

    def test_a_shell_and_an_app_pane_are_idle(self):
        for command in ("zsh", "dreamer-termapp"):
            p = states.Pane()
            states.follow(p, term(command, quiet=0, title=""), None, False, 1)
            self.assertEqual(states.describe(p), ("idle", ""))

    def test_the_most_pressing_pane_speaks_for_its_window(self):
        order = sorted(states.LEVELS, key=states.LEVELS.get, reverse=True)
        self.assertEqual(order, ["blocked", "done", "working", "idle"])


if __name__ == "__main__":
    unittest.main()
