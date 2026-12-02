import json
import queue
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from app.core import data
from app.features.notes_mixin import NotesMixin
from app.updates.update_ui import UpdateMixin
from main import NotebookApp


class AutosaveTests(unittest.TestCase):
    def test_failed_replace_keeps_original_and_retry_saves_edit(self):
        editor = SimpleNamespace(
            current_note_id="note",
            data={"notes": [{"id": "note", "title": "original"}]},
            title_entry=SimpleNamespace(get=lambda: "edited"),
            get_rich_content_spans=lambda: [{"text": "new body"}],
            save_status_label=Mock(),
        )
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "notes.json"
            path.write_text(json.dumps(editor.data), encoding="utf-8")
            before = path.read_bytes()
            with patch.multiple(data, APP_DIR=path.parent, DATA_FILE=str(path)):
                with patch.object(data.os, "replace", side_effect=OSError("simulated failure")), patch.object(data, "log_error"):
                    self.assertIs(NotesMixin.save_current_note_immediately(editor), False)
                    self.assertEqual(path.read_bytes(), before)
                    self.assertFalse(path.with_suffix(".json.tmp").exists())
                    self.assertIn("Ctrl+S", editor.save_status_label.configure.call_args.kwargs["text"])
                self.assertIsInstance(NotesMixin.save_current_note_immediately(editor), dict)
                self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["notes"][0]["title"], "edited")
                editor.save_status_label.configure.assert_called_with(text="")

    def test_autosave_failure_does_not_refresh_as_if_saved(self):
        editor = SimpleNamespace(current_note_id="note", save_current_note_immediately=lambda: False,
                                 needs_full_refresh_after_save=lambda result: False,
                                 refresh_notes_list=Mock(), update_note_card=Mock())
        NotesMixin.auto_save_current_note(editor)
        editor.refresh_notes_list.assert_not_called()
        editor.update_note_card.assert_not_called()

    def test_note_and_category_switch_leave_editor_open_on_failure(self):
        editor = SimpleNamespace(current_note_id="note", selected_category="all", auto_save_timer=None,
                                 save_current_note_immediately=lambda: False,
                                 refresh_category_list=Mock(), refresh_notes_list=Mock(), load_first_note=Mock())
        NotesMixin.select_note(editor, "other")
        NotesMixin.select_category(editor, "empty")
        self.assertEqual(editor.current_note_id, "note")
        self.assertEqual(editor.selected_category, "all")
        editor.load_first_note.assert_not_called()

    def test_close_is_blocked_until_a_retry_succeeds(self):
        editor = SimpleNamespace(save_current_note_immediately=Mock(side_effect=[False, {"title_changed": False}]),
                                 auto_save_timer="timer", after_cancel=Mock(),
                                 cleanup_unused_images=Mock(), quit=Mock(), destroy=Mock())
        with patch("main.messagebox.showwarning") as warning:
            NotebookApp.on_app_close(editor)
            warning.assert_called_once()
            editor.after_cancel.assert_not_called()
            editor.cleanup_unused_images.assert_not_called()
            editor.destroy.assert_not_called()
            NotebookApp.on_app_close(editor)
        editor.after_cancel.assert_called_once_with("timer")
        editor.cleanup_unused_images.assert_called_once()
        editor.destroy.assert_called_once()

    def test_failed_note_deletion_keeps_note_and_attachments(self):
        note = {"id": "note", "content": "[画像: example.png]"}
        editor = SimpleNamespace(current_note_id="note", data={"notes": [note]},
                                 cleanup_unused_images=Mock(), refresh_notes_list=Mock(), load_first_note=Mock())
        with patch("app.features.notes_mixin.messagebox") as dialogs, patch("app.features.notes_mixin.save_data", return_value=False):
            dialogs.askyesno.return_value = True
            NotesMixin.delete_current_note(editor)
            dialogs.showerror.assert_called_once()
        self.assertEqual(editor.data["notes"], [note])
        self.assertEqual(editor.current_note_id, "note")
        editor.cleanup_unused_images.assert_not_called()

    def test_failed_category_writes_do_not_change_selection_or_notes(self):
        for operation in ("add", "delete"):
            with self.subTest(operation=operation):
                note = {"id": "note", "category": "old"}
                editor = SimpleNamespace(selected_category="old", data={"categories": ["old"], "notes": [note]},
                                         save_current_note_immediately=Mock(return_value={}),
                                         refresh_category_list=Mock(), refresh_notes_list=Mock(), load_first_note=Mock())
                with patch("app.features.notes_mixin.messagebox") as dialogs, patch("app.features.notes_mixin.save_data", return_value=False), patch("app.features.notes_mixin.ctk.CTkInputDialog") as dialog, patch("app.features.notes_mixin.app_font"):
                    dialogs.askyesno.return_value = True
                    dialog.return_value.get_input.return_value = "new"
                    if operation == "add":
                        NotesMixin.add_category(editor)
                    else:
                        NotesMixin.delete_category(editor, "old")
                    dialogs.showerror.assert_called_once()
                self.assertEqual(editor.data, {"categories": ["old"], "notes": [{"id": "note", "category": "old"}]})
                self.assertEqual(editor.selected_category, "old")
                editor.load_first_note.assert_not_called()

    def test_update_installer_is_started_only_after_successful_save(self):
        for saved in (False, {"title_changed": False}):
            with self.subTest(saved=saved):
                editor = SimpleNamespace(widget_exists=lambda widget: True, after=Mock(),
                                         save_current_note_immediately=Mock(return_value=saved),
                                         cleanup_unused_images=Mock(), quit=Mock(), destroy=Mock())
                editor.on_app_close = lambda **kwargs: NotebookApp.on_app_close(editor, **kwargs)
                results = queue.Queue()
                results.put(("update.exe", None))
                button = Mock()
                with patch("main.messagebox.showwarning"), patch("app.updates.update_ui.launch_update_installer") as launch:
                    UpdateMixin.poll_auto_update_download(editor, results, Mock(), Mock(), button, Mock())
                    if saved is False:
                        launch.assert_not_called()
                        editor.destroy.assert_not_called()
                        self.assertEqual(button.configure.call_args.kwargs["state"], "normal")
                    else:
                        launch.assert_called_once_with("update.exe")
                        editor.destroy.assert_called_once()
                    editor.save_current_note_immediately.assert_called_once()
