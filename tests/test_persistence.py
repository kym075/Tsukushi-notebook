import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.core import data


class PersistenceTests(unittest.TestCase):
    def test_save_load_round_trip(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            path = root / 'notes.json'
            expected = data.default_data()
            expected['notes'] = [{'id': 'test', 'title': '日本語', 'content': [{'text': '本文'}]}]
            with patch.multiple(data, APP_DIR=root, DATA_FILE=str(path)):
                data.save_data(expected)
                self.assertEqual(data.load_data(), expected)
                self.assertFalse(path.with_suffix('.json.tmp').exists())

    def test_failed_replace_preserves_existing_file(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            path = root / 'notes.json'
            path.write_text(json.dumps(data.default_data()), encoding='utf-8')
            before = path.read_bytes()
            with (
                patch.multiple(data, APP_DIR=root, DATA_FILE=str(path)),
                patch.object(data.os, 'replace', side_effect=OSError('simulated write failure')),
                patch.object(data, 'log_error') as log,
            ):
                data.save_data({'notes': []})
                log.assert_called_once()
            self.assertEqual(path.read_bytes(), before)
            self.assertFalse(path.with_suffix('.json.tmp').exists())
