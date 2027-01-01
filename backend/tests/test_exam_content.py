import copy
import unittest
from types import SimpleNamespace

from test_api import fixture
from app.exams.importer import content_hash, validate_publication
from app.exams.service import grade, public_attempt


class ExamContentTests(unittest.TestCase):
    def package(self):
        package = fixture()
        package['passages'] = [
            {'id': 'p1', 'text': 'First synthetic passage.', 'source_pages': [1]},
            {'id': 'p2', 'text': 'Second synthetic passage.', 'source_pages': [2]}]
        first = package['questions'][0]
        first['passage_id'] = 'p1'
        first['formatting'] = {'stem_underlines': [first['stem'].split()[0]]}
        first['accepted_answers'] = [o['id'] for o in first['options'][:2]]
        first['answer'] = first['accepted_answers'][0]
        first['explanation']['alternatives'] = {}
        second = copy.deepcopy(first)
        second.update(id='q2', passage_id='p2')
        package['questions'] = [first, second]
        package['review']['reviewed_content_sha256'] = content_hash(package)
        return package

    def attempt(self, answers):
        return SimpleNamespace(id='synthetic-attempt', answers=answers, result=None, user_id=None,
                               started_at=1000, ends_at=4600, rhythm_eligible_since=None)

    def test_passages_formatting_and_answers_only_after_submit(self):
        package = self.package()
        validate_publication(package)
        version = SimpleNamespace(content=package, exam_id='synthetic', version=1, subject='english')
        question_id = package['questions'][0]['id']
        for option in package['questions'][0]['accepted_answers']:
            attempt = self.attempt({question_id: option, 'q2': option})
            public = public_attempt(attempt, version, 1100)
            self.assertEqual(public['questions'][0]['passage'], 'First synthetic passage.')
            self.assertEqual(public['questions'][1]['passage'], 'Second synthetic passage.')
            self.assertIn('formatting', public['questions'][0])
            for question in public['questions']:
                self.assertFalse({'answer', 'accepted_answers', 'correctOptions', 'explanation'} & question.keys())
            result = grade(attempt, version, 1100)
            self.assertEqual(result['correct'], 2)
            self.assertEqual(result['score'], 10)
            self.assertTrue(result['questions'][0]['isCorrect'])
            self.assertEqual(grade(attempt, version, 1200), result)

    def test_invalid_accepted_answer_and_missing_passage_block_publication(self):
        for mutation in (lambda p: p['questions'][0].update(accepted_answers=['missing']),
                         lambda p: p['questions'][0].update(accepted_answers=[p['questions'][0]['options'][1]['id']]),
                         lambda p: p['questions'][0].update(formatting={'stem_underlines': ['not-present-fragment']}),
                         lambda p: p['questions'][0].update(formatting={'option_underlines': {'missing': ['x']}}),
                         lambda p: p['questions'][0].update(passage_id='missing')):
            package = self.package()
            mutation(package)
            package['review']['reviewed_content_sha256'] = content_hash(package)
            with self.assertRaises(ValueError):
                validate_publication(package)

    def test_wrong_and_blank_do_not_score_and_legacy_defaults_work(self):
        package = self.package()
        version = SimpleNamespace(content=package, exam_id='synthetic', version=1, subject='english')
        q = package['questions'][0]
        wrong = next(o['id'] for o in q['options'] if o['id'] not in q['accepted_answers'])
        result = grade(self.attempt({q['id']: wrong}), version, 1100)
        self.assertEqual((result['correct'], result['incorrect'], result['unanswered']), (0, 1, 1))
        q.pop('accepted_answers')
        self.assertNotIn('answer', public_attempt(self.attempt({}), version, 1100)['questions'][0])


if __name__ == '__main__':
    unittest.main()
