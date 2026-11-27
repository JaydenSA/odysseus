import unittest

from app.discord.commands import parse_ask_command


SPECIALISTS = {
    "researcher": "Researcher",
    "qa engineer": "QA Engineer",
    "project manager": "Project Manager",
    "security reviewer": "Security Reviewer",
}


class TestDiscordSpecialistParser(unittest.TestCase):
    def test_parses_multi_word_specialist_name(self):
        self.assertEqual(
            parse_ask_command(
                "!ask QA Engineer Explain login testing.",
                SPECIALISTS,
            ),
            ("QA Engineer", "Explain login testing."),
        )

    def test_parses_project_manager(self):
        self.assertEqual(
            parse_ask_command(
                "!ask Project Manager Break this into tasks.",
                SPECIALISTS,
            ),
            ("Project Manager", "Break this into tasks."),
        )

    def test_parses_single_word_specialist(self):
        self.assertEqual(
            parse_ask_command(
                "!ask Researcher Find relevant evidence.",
                SPECIALISTS,
            ),
            ("Researcher", "Find relevant evidence."),
        )

    def test_rejects_unknown_specialist(self):
        with self.assertRaisesRegex(ValueError, "Unknown specialist"):
            parse_ask_command("!ask QA Find bugs.", SPECIALISTS)

    def test_rejects_missing_question(self):
        with self.assertRaisesRegex(ValueError, "question"):
            parse_ask_command("!ask QA Engineer", SPECIALISTS)

    def test_rejects_wrong_command(self):
        with self.assertRaises(ValueError):
            parse_ask_command("!review-all something", SPECIALISTS)


if __name__ == "__main__":
    unittest.main()
