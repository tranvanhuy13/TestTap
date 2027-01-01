import json
import os
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

from sqlalchemy import delete, event
from sqlalchemy.orm import Session, sessionmaker, with_loader_criteria

from app.db.database import Attempt, Base, ExamVersion, User, database
from app.exams.importer import content_hash, publish
from app.db.retention import GUEST_RETENTION_SECONDS, cleanup_guests
from app.exams.service import grade, iso
from test_api import fixture


class RetentionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.engine, self.factory = database(os.environ.get('TEST_DATABASE_URL') or
                                             f'sqlite:///{self.temp.name}/retention.sqlite')
        self.addCleanup(self.temp.cleanup)
        self.addCleanup(self.engine.dispose)
        Base.metadata.create_all(self.engine)
        self.prefix = uuid4().hex[:24]
        self.package = fixture()
        self.package['exam']['id'] = 'retention-' + self.prefix
        self.package['review']['reviewed_content_sha256'] = content_hash(self.package)
        self.version = publish(self.factory, self.package)
        # Scope the cleanup connection to this test's rows even on a shared QA schema.
        # Production cleanup code is unchanged; MySQL still runs the real query/row locks.
        class ScopedSession(Session):
            pass
        def restrict_reads(state):
            if state.is_select:
                state.statement = state.statement.options(
                    with_loader_criteria(Attempt, Attempt.version_id == self.version))
        event.listen(ScopedSession, 'do_orm_execute', restrict_reads)
        self.cleanup_factory = sessionmaker(self.engine, class_=ScopedSession)
        self.user = str(uuid4())
        with self.factory.begin() as session:
            session.add(User(id=self.user, google_sub='synthetic-'+self.user,
                             email='retention@example.test', name='Retention QA'))
        self.now = 2_000_000.0
        self.cutoff = self.now - GUEST_RETENTION_SECONDS

    def tearDown(self):
        with self.factory.begin() as session:
            session.execute(delete(Attempt).where(Attempt.version_id == self.version))
            session.execute(delete(ExamVersion).where(ExamVersion.id == self.version))
            session.execute(delete(User).where(User.id == self.user))

    def attempt(self, index, finished, *, account=False, result=True):
        aid = f'{self.prefix}-{index:03}'
        with self.factory.begin() as session:
            row = Attempt(id=aid, owner_hash='a'*64, user_id=self.user if account else None,
                          version_id=self.version, started_at=self.cutoff-1000,
                          ends_at=self.now+1000, answers={})
            session.add(row)
            if result:
                grade(row, session.get(ExamVersion, self.version), finished)
        return aid

    def exists(self, aid):
        with self.factory() as session:
            return session.get(Attempt, aid) is not None

    def test_seven_day_boundary_dry_run_and_account_preservation(self):
        old = self.attempt(1, self.cutoff-1)
        boundary = self.attempt(2, self.cutoff)
        recent = self.attempt(3, self.cutoff+1)
        active = self.attempt(4, self.cutoff, result=False)
        account = self.attempt(5, self.cutoff-1, account=True)
        preview = cleanup_guests(self.cleanup_factory, self.now)
        self.assertEqual(preview['mode'], 'dry-run')
        self.assertEqual(preview['deleted'], 0)
        self.assertTrue(all(self.exists(x) for x in [old,boundary,recent,active,account]))
        applied = cleanup_guests(self.cleanup_factory, self.now, apply=True)
        self.assertEqual(applied['deleted'], 2)
        self.assertFalse(self.exists(old))
        self.assertFalse(self.exists(boundary))
        self.assertTrue(all(self.exists(x) for x in [recent,active,account]))
        # Re-running does not affect newer, unfinished or account-owned attempts.
        cleanup_guests(self.cleanup_factory, self.now, apply=True)
        self.assertTrue(all(self.exists(x) for x in [recent,active,account]))

    def test_invalid_results_are_preserved(self):
        aids = []
        for index, stamp in enumerate(['bad', '2020-01-01', iso(self.cutoff-2000),
                                        iso(self.now+2000), None]):
            aid = self.attempt(index+10, self.cutoff)
            aids.append(aid)
            with self.factory.begin() as session:
                row = session.get(Attempt, aid)
                row.result = {**row.result, 'submittedAt': stamp}
        applied = cleanup_guests(self.cleanup_factory, self.now, apply=True)
        self.assertEqual(applied['invalid_skipped'], len(aids))
        self.assertTrue(all(self.exists(aid) for aid in aids))

    def test_keyset_pagination_and_batch_limit(self):
        # Explicit cursor isolates this test's synthetic records on a shared QA database.
        aids = [self.attempt(i, self.cutoff-1) for i in range(20,25)]
        first = cleanup_guests(self.cleanup_factory, self.now, apply=True, batch_size=2,
                               after=self.prefix+'-019')
        self.assertEqual(first['deleted'], 2)
        self.assertEqual(first['next_cursor'], aids[1])
        second = cleanup_guests(self.cleanup_factory, self.now, apply=True, batch_size=2,
                                after=first['next_cursor'])
        self.assertEqual(second['deleted'], 2)
        cleanup_guests(self.cleanup_factory, self.now, apply=True, batch_size=1, after=second['next_cursor'])
        self.assertFalse(any(self.exists(aid) for aid in aids))
        for kwargs in [{'batch_size':0}, {'batch_size':1001}, {'after':'x'*37}]:
            with self.assertRaises(ValueError):
                cleanup_guests(self.cleanup_factory, self.now, **kwargs)

    def test_cli_defaults_to_dry_run(self):
        from unittest.mock import patch
        from contextlib import redirect_stdout
        from io import StringIO
        from app.cli import main
        aid = self.attempt(50, self.cutoff-1)
        output = StringIO()
        with patch('app.cli.database', return_value=(self.engine,self.cleanup_factory)), \
                patch('app.cli.time.time', return_value=self.now), \
                patch('sys.argv', ['testtap', 'cleanup-guests']), redirect_stdout(output):
            main()
        self.assertEqual(json.loads(output.getvalue())['deleted'], 0)
        self.assertTrue(self.exists(aid))

    @unittest.skipUnless(os.environ.get('TEST_DATABASE_URL', '').startswith('mysql'),
                         'Concurrent row locks require MySQL')
    def test_two_cleanup_workers_do_not_double_delete(self):
        aids = [self.attempt(i, self.cutoff-1) for i in range(60,63)]
        def clean(_):
            return cleanup_guests(self.cleanup_factory, self.now, apply=True)['deleted']
        with ThreadPoolExecutor(max_workers=2) as pool:
            counts = list(pool.map(clean, range(2)))
        self.assertEqual(sum(counts), len(aids))
        self.assertFalse(any(self.exists(aid) for aid in aids))
