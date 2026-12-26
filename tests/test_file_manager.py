import tempfile
import unittest
from pathlib import Path

import file_manager


class FileManagerTests(unittest.TestCase):
    def test_protection_allows_user_profile_but_blocks_windows_tree(self):
        file_manager._assert_not_protected(Path(r"C:\Users\Toshiba\Downloads\photo.jpg"))
        with self.assertRaises(PermissionError):
            file_manager._assert_not_protected(Path(r"C:\Windows\System32\kernel32.dll"))

    def test_validate_name_rejects_paths_and_windows_devices(self):
        for value in ("../secret", "bad/name", "CON", "  "):
            with self.subTest(value=value), self.assertRaises(ValueError):
                file_manager.validate_name(value)

    def test_safe_relative_path_rejects_traversal(self):
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaises(ValueError):
                file_manager.safe_relative_path(temp, "..\\outside", writing=True)

    def test_create_file_does_not_overwrite(self):
        with tempfile.TemporaryDirectory() as temp:
            created = file_manager.create_file(temp, "assistant.py", content="print('hi')")
            self.assertEqual(created.read_text(encoding="utf-8"), "print('hi')")
            with self.assertRaises(FileExistsError):
                file_manager.create_file(temp, "assistant.py", content="overwrite")
            self.assertEqual(created.read_text(encoding="utf-8"), "print('hi')")

    def test_copy_and_rename_do_not_overwrite(self):
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / "source"
            destination = Path(temp) / "destination"
            source.mkdir()
            destination.mkdir()
            (source / "notes.txt").write_text("original", encoding="utf-8")
            copied = file_manager.copy_path(source / "notes.txt", destination)
            self.assertEqual(copied.read_text(encoding="utf-8"), "original")
            with self.assertRaises(FileExistsError):
                file_manager.copy_path(source / "notes.txt", destination)
            renamed = file_manager.rename_path(copied, "renamed.txt")
            self.assertEqual(renamed.name, "renamed.txt")

    def test_create_folder_and_file_request_parsing(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = file_manager.create_folder(temp, "Project Files")
            self.assertTrue(folder.is_dir())
        self.assertEqual(
            file_manager.parse_file_request("Create a folder named Projects in drive D"),
            {"action": "create_folder", "name": "projects", "drive": "D"},
        )
        self.assertEqual(
            file_manager.parse_file_request("Create a Python file named assistant.py in drive D, inside the AI folder"),
            {"action": "create_file", "name": "assistant.py", "drive": "D", "inside": "ai"},
        )

    def test_parse_search_and_disk_requests(self):
        self.assertEqual(
            file_manager.parse_file_request("Search for all Python files in drive F"),
            {"action": "search_files", "pattern": "*.py", "drive": "F"},
        )
        self.assertEqual(
            file_manager.parse_file_request("How much free space does drive D have"),
            {"action": "disk_space", "drive": "D"},
        )
        self.assertEqual(
            file_manager.parse_file_request("Find my React project"),
            {"action": "find_project", "name": "react"},
        )
        self.assertEqual(
            file_manager.parse_file_request("Read document roadmap in drive D"),
            {"action": "read_document", "name": "roadmap", "location": "D"},
        )

    def test_parse_operations_that_need_confirmation(self):
        self.assertEqual(
            file_manager.parse_file_request("Move folder Projects from drive D to drive F"),
            {"action": "move_path", "name": "projects", "source_drive": "D", "destination_drive": "F"},
        )
        self.assertEqual(
            file_manager.parse_file_request("Empty the Recycle Bin"),
            {"action": "empty_recycle_bin"},
        )


if __name__ == "__main__":
    unittest.main()
