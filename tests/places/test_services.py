import unittest

from apps.places.services import validate_title


class ValidateTitleTests(unittest.TestCase):
    def test_removes_only_outer_whitespace(self):
        self.assertEqual(validate_title("  Музей  ИЗО  "), "Музей  ИЗО")

    def test_rejects_empty_and_whitespace_only_titles(self):
        for title in ("", "   "):
            with self.subTest(title=title):
                with self.assertRaisesRegex(ValueError, "^Укажите название$"):
                    validate_title(title)

    def test_accepts_title_at_length_limit_after_trimming(self):
        title = "я" * 100
        self.assertEqual(validate_title(f"  {title}  "), title)

    def test_rejects_title_over_length_limit(self):
        with self.assertRaisesRegex(ValueError, "^Слишком длинное значение$"):
            validate_title("я" * 101)

    def test_removes_tabs_and_newlines_from_edges(self):
        self.assertEqual(validate_title("\tМузей ИЗО\n"), "Музей ИЗО")
        with self.assertRaisesRegex(ValueError, "^Укажите название$"):
            validate_title("\t\n")
