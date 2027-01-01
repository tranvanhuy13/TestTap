import random
import unittest

from backend.app.exams.quick_practice import can_shuffle_question_options, capabilities, configure


class QuickPracticeShuffleGuardTest(unittest.TestCase):
    def test_error_correction_question_with_inline_option_markers_is_not_shuffled(self):
        error_q = {
            "id": "q45",
            "stem": "All [A: of] the students [B: should] submit [C: their] work [D: timely].",
            "options": [{"id": "A"}, {"id": "B"}, {"id": "C"}, {"id": "D"}],
        }
        normal_q = {
            "id": "q1",
            "stem": "Choose the correct answer.",
            "options": [{"id": "A"}, {"id": "B"}, {"id": "C"}, {"id": "D"}],
        }
        self.assertFalse(can_shuffle_question_options(error_q))
        self.assertTrue(can_shuffle_question_options(normal_q))

        content = {
            "exam": {"duration_seconds": 3600},
            "passages": [],
            "questions": [normal_q, error_q],
        }
        cfg = configure(
            content,
            mode="full",
            shuffle_questions=False,
            shuffle_options=True,
            rng=random.Random(42),
        )
        self.assertEqual(cfg["optionIds"]["q45"], ["A", "B", "C", "D"])
        self.assertEqual(sorted(cfg["optionIds"]["q1"]), ["A", "B", "C", "D"])

    def test_capabilities_disables_option_shuffle_if_all_questions_have_inline_markers(self):
        content = {
            "exam": {"duration_seconds": 600},
            "passages": [],
            "questions": [
                {
                    "id": "q45",
                    "stem": "She [A: go] to [B: school] [C: every] [D: day].",
                    "options": [{"id": "A"}, {"id": "B"}, {"id": "C"}, {"id": "D"}],
                }
            ],
        }
        self.assertFalse(capabilities(content)["shuffleOptionsAvailable"])


if __name__ == "__main__":
    unittest.main()
