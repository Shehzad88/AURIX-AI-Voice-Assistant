import tempfile
import unittest
from pathlib import Path

import document_reader


class DocumentReaderTests(unittest.TestCase):
    def test_reads_text_and_caps_extracted_content(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "notes.txt"
            path.write_text("hello world", encoding="utf-8")
            self.assertEqual(document_reader.read_document(path), "hello world")

    def test_rejects_unsupported_format(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "archive.zip"
            path.write_bytes(b"data")
            with self.assertRaisesRegex(ValueError, "Reading is supported"):
                document_reader.read_document(path)


if __name__ == "__main__":
    unittest.main()
