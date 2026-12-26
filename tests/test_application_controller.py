import os
import unittest
from unittest.mock import patch

from pc_control.controller import ApplicationController


class ApplicationControllerTests(unittest.TestCase):
    def test_default_aliases_are_resolved(self):
        controller = ApplicationController()
        self.assertEqual(controller.resolve_alias("vscode"), "visual studio code")
        self.assertEqual(controller.resolve_alias("browser"), "microsoft edge")

    def test_configured_aliases_override_defaults(self):
        with patch.dict(os.environ, {"VOICE_APP_ALIASES": '{"my editor":"custom editor"}'}):
            controller = ApplicationController()
        self.assertEqual(controller.resolve_alias("my editor"), "custom editor")


if __name__ == "__main__":
    unittest.main()
