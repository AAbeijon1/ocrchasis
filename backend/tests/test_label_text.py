import os
import sys
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.services.label_text import normalize_motor


class NormalizeMotorTest(unittest.TestCase):
    def test_ascii_asterisk_preserved(self):
        self.assertEqual(normalize_motor("*123*"), ("*123*", []))

    def test_non_ascii_star_omitted_without_substitution(self):
        self.assertEqual(normalize_motor("★123★"), ("123", ["★", "★"]))

    def test_non_ascii_sparkle_omitted(self):
        self.assertEqual(normalize_motor("✳123✳"), ("123", ["✳", "✳"]))

    def test_fullwidth_asterisk_omitted(self):
        self.assertEqual(normalize_motor("＊123＊"), ("123", ["＊", "＊"]))

    def test_internal_space_preserved(self):
        self.assertEqual(normalize_motor("*12 3*"), ("*12 3*", []))

    def test_internal_space_preserved_exact(self):
        self.assertEqual(normalize_motor("Z288MW CT107795"), ("Z288MW CT107795", []))

    def test_case_preserved(self):
        self.assertEqual(normalize_motor("AbC123"), ("AbC123", []))

    def test_single_asterisk_not_balanced(self):
        self.assertEqual(normalize_motor("123*"), ("123*", []))

    def test_multiple_edge_asterisks_preserved(self):
        self.assertEqual(normalize_motor("**123**"), ("**123**", []))

    def test_non_ascii_letters_omitted(self):
        self.assertEqual(normalize_motor("ñÁ123"), ("123", ["ñ", "Á"]))

    def test_outer_whitespace_trimmed_and_layout_whitespace_removed(self):
        self.assertEqual(normalize_motor(" A B\tC\n1 "), ("A BC1", []))

    def test_no_ocr_substitution(self):
        self.assertEqual(normalize_motor("1O0I1L"), ("1O0I1L", []))

    def test_ascii_commands_preserved_for_zpl_escaping(self):
        self.assertEqual(normalize_motor("A^B~C_D"), ("A^B~C_D", []))

    def test_empty(self):
        self.assertEqual(normalize_motor(""), ("", []))
        self.assertEqual(normalize_motor(None), ("", []))


if __name__ == "__main__":
    unittest.main()
