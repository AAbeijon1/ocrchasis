import os
import sys
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.services.match_service import compute_match


class ExactMatchTest(unittest.TestCase):
    def test_identical(self):
        res = compute_match("Z288MWCT107795", "Z288MWCT107795")
        self.assertTrue(res["match"])
        self.assertEqual(res["similarity"], 1.0)

    def test_space_in_label_is_ng(self):
        res = compute_match("Z288MWCT107795", "Z288MW CT107795")
        self.assertFalse(res["match"])

    def test_space_in_motor_is_ng(self):
        res = compute_match("Z288MW CT107795", "Z288MWCT107795")
        self.assertFalse(res["match"])

    def test_double_space_is_ng(self):
        res = compute_match("A B", "A  B")
        self.assertFalse(res["match"])

    def test_case_is_significant(self):
        res = compute_match("AbC123", "abc123")
        self.assertFalse(res["match"])

    def test_asterisk_is_significant(self):
        self.assertTrue(compute_match("*123*", "*123*")["match"])
        self.assertFalse(compute_match("*123*", "123")["match"])

    def test_outer_whitespace_ignored(self):
        self.assertTrue(compute_match("  ABC123\n", "ABC123")["match"])

    def test_missing_text_not_evaluable(self):
        self.assertIsNone(compute_match("", "ABC")["match"])
        self.assertIsNone(compute_match("ABC", "")["match"])
        self.assertIsNone(compute_match(None, None)["match"])


if __name__ == "__main__":
    unittest.main()
