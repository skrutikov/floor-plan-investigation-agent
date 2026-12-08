"""Offline agent orchestration tests; no API key or model requests."""
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from openai import OpenAIError

from floorplan_agent.agent import investigate
from floorplan_agent.detector import compare_plans
from floorplan_agent.evidence import load_evidence
from floorplan_agent.models import load_plan

CASE = Path(__file__).resolve().parents[1] / 'data/cases/added_partition'


def call(name, args):
    return SimpleNamespace(type='function_call', name=name, arguments=json.dumps(args), call_id=name)


class FakeClient:
    def __init__(self, *steps):
        self.steps = iter(steps)
        self.requests = []
        self.responses = SimpleNamespace(create=self.create)

    def create(self, **kwargs):
        self.requests.append({**kwargs, 'input': list(kwargs['input'])})
        step = next(self.steps)
        if isinstance(step, Exception):
            raise step
        return SimpleNamespace(status='completed', output=[step],
                               usage=SimpleNamespace(input_tokens=10, output_tokens=5))


def search():
    return call('search_evidence', dict(min_x=4, min_y=2, max_x=4, max_y=6, margin=0, source=None))


def inspect(id):
    return call('inspect_evidence', {'evidence_id': id})


def submit(status, ids=()):
    return call('submit_conclusion', {'status': status, 'explanation': 'Scripted test conclusion', 'evidence_ids': list(ids)})


@pytest.fixture
def case():
    comparison = compare_plans(load_plan(CASE / 'preliminary.json'), load_plan(CASE / 'detailed.json'))
    return comparison, load_evidence(CASE / 'evidence_supported.json')


@pytest.mark.parametrize('status', ['supported', 'contradicted', 'inconclusive'])
def test_tool_loop(case, status):
    comparison, _ = case
    scenario = 'ambiguous' if status == 'inconclusive' else status
    evidence = load_evidence(CASE / f'evidence_{scenario}.json')
    client = FakeClient(search(), inspect('e01'), inspect('e02'), submit(status, ['e01', 'e02']))
    report = investigate(comparison, evidence, client)
    assert report.status == status
    assert report.termination == 'submitted'
    assert report.evidence_ids == ('e01', 'e02')
    assert report.requests == 4 and report.input_tokens == 40 and report.output_tokens == 20
    assert report.human_review_required
    assert 'observation' not in client.requests[0]['input'][0]['content']
    assert scenario not in client.requests[0]['input'][0]['content']
    search_output = json.loads(client.requests[1]['input'][-1]['output'])
    assert [record['id'] for record in search_output['records']] == ['e01', 'e02']
    assert all('observation' not in record for record in search_output['records'])
    for request_index, evidence_id in ((2, 'e01'), (3, 'e02')):
        inspection_output = json.loads(client.requests[request_index]['input'][-1]['output'])
        record = inspection_output['record']
        assert record['id'] == evidence_id
        assert record['observation'] == evidence.get(evidence_id).observation
    assert [t.tool for t in report.trace] == ['search_evidence', 'inspect_evidence', 'inspect_evidence', 'submit_conclusion']


def test_uninspected_citation_rejected(case):
    client = FakeClient(submit('supported', ['e01']), submit('inconclusive'))
    report = investigate(*case, client)
    assert report.status == 'inconclusive'
    assert 'error' in report.trace[0].result


def test_decisive_without_evidence(case):
    report = investigate(*case, FakeClient(submit('supported')), max_rounds=1)
    assert report.termination == 'round_limit'
    assert 'error' in report.trace[0].result


def test_inspect_before_search(case):
    report = investigate(*case, FakeClient(inspect('e01'), submit('inconclusive')), max_rounds=2)
    assert report.status == 'inconclusive'
    assert 'error' in report.trace[0].result


def test_invalid_bounds_and_recovery(case):
    bad = call('search_evidence', dict(min_x=5, min_y=2, max_x=4, max_y=6, margin=0, source=None))
    report = investigate(*case, FakeClient(bad, search(), submit('inconclusive')))
    assert 'error' in report.trace[0].result
    assert len(report.trace[1].result['records']) == 2


def test_unknown_tool(case):
    report = investigate(*case, FakeClient(call('delete_plan', {})), max_rounds=1)
    assert 'error' in report.trace[0].result


def test_round_limit(case):
    report = investigate(*case, FakeClient(search(), search()), max_rounds=2)
    assert report.status == 'inconclusive' and report.termination == 'round_limit'
    assert report.requests == 2


def test_api_failure(case):
    report = investigate(*case, FakeClient(OpenAIError('private error detail')))
    assert report.termination == 'api_error'
    assert 'private error detail' not in report.explanation


def test_no_tool_response(case):
    report = investigate(*case, FakeClient(SimpleNamespace(type='message')))
    assert report.termination == 'invalid_response'


def test_no_changes(case):
    plan = load_plan(CASE / 'preliminary.json')
    report = investigate(compare_plans(plan, plan), case[1], None)
    assert report.status == 'no_changes' and report.requests == 0


def test_wrong_property(case):
    with pytest.raises(ValueError, match='same property'):
        investigate(case[0], case[1].model_copy(update={'property_id': 'other'}), None)


def test_budget_reserves_submission(case):
    client = FakeClient(search(), submit('inconclusive'))
    report = investigate(*case, client, max_rounds=2)
    assert report.termination == 'submitted'
    assert len(client.requests[0]['tools']) == 3
    assert [t['name'] for t in client.requests[1]['tools']] == ['submit_conclusion']
    assert 'Round 1 of 2' in client.requests[0]['instructions']
    assert 'Final round' in client.requests[1]['instructions']


def test_final_round_rejects_search(case):
    report = investigate(*case, FakeClient(search()), max_rounds=1)
    assert report.termination == 'round_limit'
    assert 'Final round' in report.trace[0].result['error']


def test_duplicate_search_rejected(case):
    client = FakeClient(search(), search(), submit('inconclusive'))
    report = investigate(*case, client)
    assert report.termination == 'submitted'
    assert report.trace[0].result['new_ids'] == ['e01', 'e02']
    assert 'Identical search' in report.trace[1].result['error']


def test_duplicate_inspection_rejected(case):
    report = investigate(*case, FakeClient(search(), inspect('e01'), inspect('e01'), submit('inconclusive', ['e01'])))
    assert 'already inspected' in report.trace[2].result['error']


def test_reference_following(case):
    comparison, _ = case
    evidence = load_evidence(CASE / 'evidence_remote_clue.json')
    remote = call('search_evidence', dict(min_x=1, min_y=1, max_x=1, max_y=1, margin=0, source='site_note'))
    client = FakeClient(search(), inspect('e01'), inspect('e02'), remote,
                        inspect('e04'), submit('supported', ['e01', 'e04']))
    report = investigate(comparison, evidence, client)
    assert report.status == 'supported'
    assert report.trace[3].result['new_ids'] == ['e03', 'e04']
    assert 'references' in client.requests[0]['instructions']
    assert 'outside the changed geometry' in client.requests[0]['instructions']


def test_original_policy_keeps_original_behavior(case):
    from floorplan_agent.agent import INSTRUCTIONS
    client = FakeClient(search(), search())
    report = investigate(*case, client, max_rounds=2, policy='v1')
    assert report.termination == 'round_limit'
    assert all(len(req['tools']) == 3 and req['instructions'] == INSTRUCTIONS for req in client.requests)
    assert report.trace[0].result == report.trace[1].result
    assert 'new_ids' not in report.trace[0].result
