import unittest

from voice.wake_word import remove_wake_word


class WakeWordTests(unittest.TestCase):
    def test_removes_configured_leading_phrase_case_insensitively(self):
        self.assertEqual(remove_wake_word("Hey Assistant, open YouTube", "hey assistant"), "open YouTube")

    def test_rejects_utterance_without_wake_phrase(self):
        self.assertIsNone(remove_wake_word("open YouTube", "hey assistant"))

    def test_empty_configuration_keeps_legacy_mode(self):
        self.assertEqual(remove_wake_word("open YouTube", ""), "open YouTube")


if __name__ == "__main__":
    unittest.main()
