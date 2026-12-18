import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).parents[1]))
from resume_policy import NETWORK, validate_resume, validate_resume_plan


class ResumeTests(unittest.TestCase):
    def setUp(self):
        self.deployment = {'stack_id': 'fixture-stack'}
        self.job = {'stack-id': 'fixture-stack', 'lifecycle-state': 'FAILED'}
        self.state = {'resources': [{'mode': 'managed', 'type': x.split('.')[0],
                                   'name': 'testtap', 'instances': [{}]} for x in NETWORK]}

    def check(self, **kwargs):
        values = dict(deployment=self.deployment, previous_job=self.job, state=self.state,
                      active_jobs=[], current_cidr='8.8.8.8/32', variables={'admin_cidr': '8.8.8.8/32'})
        values.update(kwargs)
        return validate_resume(**values)

    def test_failed_partial_allocation_can_resume(self):
        self.check()

    def test_busy_changed_ip_stack_and_repeated_retry_are_rejected(self):
        for kwargs in ({'active_jobs': [{}]}, {'current_cidr': '1.1.1.1/32'},
                       {'previous_job': dict(self.job, **{'stack-id': 'other'})},
                       {'deployment': dict(self.deployment, attempt_history=[{}])},
                       {'previous_job': dict(self.job, **{'lifecycle-state': 'IN_PROGRESS'})}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                self.check(**kwargs)

    def test_missing_or_unexpected_state_is_rejected(self):
        for resources in ([], self.state['resources'] + [{'mode': 'managed', 'type': 'oci_core_instance',
                                                        'name': 'testtap', 'instances': [{}]}]):
            with self.assertRaises(ValueError):
                self.check(state={'resources': resources})

    def test_retry_plan_preserves_every_network(self):
        plan = {'resource_changes': [{'address': x, 'change': {'actions': ['no-op']}} for x in NETWORK]
                + [{'address': 'oci_core_instance.testtap', 'change': {'actions': ['create']}}]}
        validate_resume_plan(plan)
        for action in (['create'], ['update'], ['delete', 'create']):
            altered = copy.deepcopy(plan)
            altered['resource_changes'][0]['change']['actions'] = action
            with self.assertRaises(ValueError):
                validate_resume_plan(altered)
