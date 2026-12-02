import tkinter as tk
import unittest
from typing import Any
from unittest.mock import Mock, patch

from main import NotebookApp
from app.features.notes_mixin import NotesMixin


class NoteSearchTests(unittest.TestCase):
    def setUp(self):
        self.tcl = tk.Tcl()
        self.notes: Any = NotesMixin()
        self.notes.note_search_var = tk.StringVar(master=self.tcl, value="")
        self.notes.note_sort_var = tk.StringVar(master=self.tcl, value="名前順")
        self.notes.selected_category = "数学"
        self.notes.data = {"notes": [
            {"id": "title", "title": "Python 10", "content": "", "category": "数学"},
            {"id": "body", "title": "ノート", "content": "旧形式のPython入門", "category": "数学"},
            {"id": "outside", "title": "Python 2", "content": [], "category": "英語"},
            {"id": "other", "title": "別のノート", "content": [], "category": "数学"},
        ]}

    def filtered_ids(self, query):
        self.notes.note_search_var.set(query)
        return [note["id"] for note in self.notes.get_filtered_notes()]

    def test_substring_in_title_or_body_within_selected_genre(self):
        self.assertEqual(self.filtered_ids("  YtHon  "), ["title", "body"])

    def test_rich_body_match_can_cross_formatting_spans(self):
        self.notes.data["notes"][1]["content"] = [
            {"text": "二次", "bold": True}, {"text": "方程式", "color": "red"},
        ]
        self.assertEqual(self.filtered_ids("次方程"), ["body"])

    def test_image_markers_are_not_searchable(self):
        self.notes.data["notes"][1]["content"] = [
            {"text": "本文\n[image:添付.png|width=350]\n"}, {"text": "補足"},
        ]
        self.notes.data["notes"][3]["content"] = "📷 [画像:添付.jpg]\n別の本文"
        self.assertEqual(self.filtered_ids("添付"), [])
        self.assertEqual(self.filtered_ids("補足"), ["body"])

    def test_visible_text_in_span_after_image_marker_is_searchable(self):
        self.notes.data["notes"][1]["content"] = [
            {"text": "[image:figure.png|width=350]"},
            {"text": "図の解説", "bold": True},
        ]
        self.assertEqual(self.filtered_ids("図の解説"), ["body"])

    def test_all_genres_keep_natural_sort_order(self):
        self.notes.selected_category = "全て"
        self.notes.note_search_var.set("python")
        ordered = self.notes.sort_notes(self.notes.get_filtered_notes())
        self.assertEqual([note["id"] for note in ordered], ["outside", "title", "body"])

    def test_clearing_query_restores_current_genre(self):
        self.assertEqual(self.filtered_ids("python"), ["title", "body"])
        self.assertEqual(self.filtered_ids(" \t "), ["title", "body", "other"])

    def test_autosave_refreshes_membership_with_creation_order(self):
        self.notes.current_note_id = "other"
        self.notes.note_sort_var.set("新しい順")
        self.notes.note_search_var.set("python")
        self.notes.title_entry = Mock()
        self.notes.title_entry.get.return_value = "別のノート"
        self.notes.get_rich_content_spans = Mock(return_value=[{"text": "Pythonを追記"}])
        visible = []
        self.notes.refresh_notes_list = lambda: visible.extend(
            note["id"] for note in self.notes.get_filtered_notes()
        )
        self.notes.update_note_card = Mock()
        with patch("app.features.notes_mixin.save_data"):
            self.notes.auto_save_current_note()
        self.assertIn("other", visible)

    def test_switching_genre_to_no_matches_does_not_discard_open_note(self):
        self.notes.current_note_id = "other"
        self.notes.note_search_var.set("python")
        self.notes.title_entry = Mock()
        self.notes.editor = Mock()
        self.notes.refresh_category_list = Mock()
        self.notes.refresh_notes_list = Mock()
        self.notes.select_category("世界史")
        self.assertEqual(self.notes.current_note_id, "other")
        self.notes.title_entry.delete.assert_not_called()
        self.notes.editor.delete.assert_not_called()

    def test_search_field_updates_list_without_switching_open_note(self):
        self.notes.current_note_id = "other"
        self.notes.add_new_note = Mock()
        seen_ids = []
        self.notes.refresh_notes_list = lambda: seen_ids.append(
            [note["id"] for note in self.notes.get_filtered_notes()]
        )
        with patch("main.ctk") as widgets, patch("main.app_font"):
            widgets.StringVar.side_effect = lambda **kw: tk.StringVar(master=self.tcl, **kw)
            NotebookApp.create_notes_list(self.notes)
            field_var = widgets.CTkEntry.call_args.kwargs["textvariable"]
        field_var.set("python")
        self.assertEqual(seen_ids, [["title", "body"]])
        self.assertEqual(self.notes.current_note_id, "other")

    def test_no_search_matches_has_distinct_empty_message(self):
        self.notes.notes_scrollable = Mock()
        self.notes.notes_scrollable.winfo_children.return_value = []
        self.notes.list_title = Mock()
        self.notes.apply_app_fonts = Mock()
        self.notes.note_search_var.set("一致しない")
        with patch("app.features.notes_mixin.ctk.CTkLabel") as label, patch("app.features.notes_mixin.app_font"):
            self.notes.refresh_notes_list()
        self.assertEqual(label.call_args.kwargs["text"], "検索結果がありません")
