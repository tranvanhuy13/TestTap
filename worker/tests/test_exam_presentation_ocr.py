"""Tests for OCR question segmentation, vertical-rule cleanup, and OCR suspect reporting."""

from __future__ import annotations

import unittest

from worker.exam_builder import build_exam_package


SCREENSHOT_LIKE_OCR_TEXT = (
    "Mã đề 101\n"
    "Câu 4: Cho hàm số bậc ba y = f(x) có đồ thị là đường cong trong hình bên. "
    "Số 1 nghiệm thực của phương trình f(x) = 2 là “== A.1. Oe aS C. 2. . 0. '—1 My Z5 = Bia Ne | "
    "Câu 5: Cho số phức 2 = 2024 - 2í. Số phức liên hợp của z là | "
    "A. 2 + 2024i. Q8 2024 + 2i. C. -2 + 2024. D. -2024 + 2¡. | "
    "âu 6: Cho khối nón có diện tích day B = 8 và chiều cao h = 9. Thể tích của khối nón đã cho bằng | "
    "(924 B. 216. C. 192. D. 72. "
    "Cầu 7: Trong không gian Oxyz, cho mặt cầu (S):x2 + y? + z2 - 2x + 4y - 2z - 3 = 0. "
    "Tâm của (S) | có tọa độ là Si | A.(1; - 2;1). (2; - 4; 2). cồn 4; - 2). D. (-1; 2; - 1). | "
    "Câu 8: Cho khối lăng trụ tám giác có thé tích V = 36a và diện tích đáy B = 4a“. "
    "Chiều cao của khối | lăng trụ đã cho bằng | A, 27a. B. 3a. es) 9a. D. 60. | "
    "Câu 9: Cho hàm số y = f(x) có dao hàm f'(x) =2 - x, Vx € R. Hàm số đã cho đồng biến trên | "
    "khoáng nào dưới đây? si | A. (0;5). @b +00 ), C. (-00; 2) . D. (-c; +0). a ss : =2. VyS=o0 Zt1 rà i | "
    "Câu 10: Trong không gian Oxyz, cho đường thang Caan s5 Điểm nào dưới đây | ộc đ? C"
)


class ExamPresentationOcrTests(unittest.TestCase):
    def test_splits_ocr_merged_questions_with_pipes_and_typos(self):
        result = build_exam_package(
            [{"page": 1, "text": SCREENSHOT_LIKE_OCR_TEXT}],
            [{"page": 1, "text": "4. A\n5. B\n6. D\n7. A\n8. C\n9. C\n10. B"}],
            subject="math",
            exam_code="101",
            extractor="tesseract_ocr",
        )
        questions = result["package"]["questions"]
        self.assertEqual([q["id"] for q in questions], [f"q{n}" for n in range(4, 11)])

        by_id = {q["id"]: q for q in questions}
        # Câu 4 no longer swallows Câu 5..10.
        self.assertNotIn("Câu 5", by_id["q4"]["stem"])
        self.assertNotIn("Cầu 7", by_id["q6"]["stem"])
        # Câu 8 recovers "A, 27a." before "B. 3a."
        opts8 = {o["id"]: o["text"] for o in by_id["q8"]["options"]}
        self.assertEqual(opts8["A"], "27a.")
        self.assertEqual(opts8["B"], "3a. es) 9a.")
        self.assertEqual(opts8["D"], "60.")

        # OCR suspects and clear warning are reported explicitly.
        suspects = {item["number"]: item["reasons"] for item in result["summary"]["ocr_suspect_questions"]}
        self.assertIn(4, suspects)
        self.assertIn(7, suspects)
        self.assertIn(9, suspects)
        self.assertTrue(any("Nghi lỗi nhận dạng OCR" in w for w in result["warnings"]))

    def test_preserves_absolute_value_pipes_and_prose_references(self):
        text = (
            "Mã đề 102\n"
            "Câu 1: Giá trị của |x - 2| + |x + 1| tại x = 0 là (tham khảo lại. Câu 1: không tách).\n"
            "A. 1   B. 2   C. 3   D. 4\n"
            "Câu 2: Theo hậu quả 3. Tính |y| khi y = -5.\n"
            "A. -5   B. 0   C. 5   D. 10\n"
        )
        result = build_exam_package(
            [{"page": 1, "text": text}],
            [{"page": 1, "text": "1. C\n2. C"}],
            subject="math",
            exam_code="102",
            extractor="tesseract_ocr",
        )
        questions = result["package"]["questions"]
        self.assertEqual([q["id"] for q in questions], ["q1", "q2"])
        self.assertIn("|x - 2| + |x + 1|", questions[0]["stem"])
        self.assertIn("|y|", questions[1]["stem"])
        self.assertEqual(result["summary"]["ocr_suspect_questions"], [])


if __name__ == "__main__":
    unittest.main()
