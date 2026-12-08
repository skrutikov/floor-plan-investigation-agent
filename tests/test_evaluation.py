"""Offline checks for evaluation design, baselines and scoring."""
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from floorplan_agent.agent import Investigation
from floorplan_agent.detector import compare_plans
from floorplan_agent.evaluation import EvalRun, fixed_records, one_shot, run_evaluation, summarize
from floorplan_agent.evidence import load_evidence
from floorplan_agent.models import load_plan

DATA = Path(__file__).resolve().parents[1] / 'data'
CASE = DATA / 'cases/added_partition'


@pytest.fixture
def comparison():
    return compare_plans(load_plan(CASE / 'preliminary.json'), load_plan(CASE / 'detailed.json'))


class FakeClient:
    def __init__(self, status='supported', ids=('e01', 'e02')):
        self.requests = []
        self.responses = SimpleNamespace(create=self.create)
        self.status, self.ids = status, ids

    def create(self, **kwargs):
        self.requests.append(kwargs)
        args = json.dumps({'status': self.status, 'explanation': 'Scripted', 'evidence_ids': self.ids})
        return SimpleNamespace(status='completed',
                               output=[SimpleNamespace(type='function_call', name='submit_conclusion', arguments=args, call_id='done')],
                               usage=SimpleNamespace(input_tokens=20, output_tokens=10))


def test_fixed_retrieval(comparison):
    evidence = load_evidence(CASE / 'evidence_supported.json')
    assert [r.id for r in fixed_records(comparison, evidence)] == ['e01', 'e02']


@pytest.mark.parametrize('method,ids', [('all_context', ['e01', 'e02', 'e03']),
                                         ('fixed_retrieval', ['e01', 'e02'])])
def test_one_shot(comparison, method, ids):
    client = FakeClient()
    report = one_shot(comparison, load_evidence(CASE / 'evidence_supported.json'), client, method=method)
    payload = json.loads(client.requests[0]['input'][0]['content'])
    assert sorted(payload) == ['comparison', 'records']
    assert [r['id'] for r in payload['records']] == ids
    assert all('observation' in r for r in payload['records'])
    assert report.status == 'supported' and report.requests == 1
    assert report.input_tokens == 20 and report.output_tokens == 10


def test_reject_unavailable_citation(comparison):
    report = one_shot(comparison, load_evidence(CASE / 'evidence_supported.json'),
                      FakeClient(ids=['e03']), method='fixed_retrieval')
    assert report.termination == 'invalid_response'


def test_remote_clue(comparison):
    store = load_evidence(CASE / 'evidence_remote_clue.json')
    assert [r.id for r in fixed_records(comparison, store)] == ['e01', 'e02']
    assert store.get('e04').observation


def test_failure_not_correct_abstention():
    def row(expected, status, termination):
        report = Investigation(property_id='p', before_revision='a', after_revision='b',
                               model='test', status=status, explanation='test', evidence_ids=(),
                               termination=termination, trace=(), requests=1, input_tokens=0,
                               output_tokens=0, elapsed_seconds=0)
        return EvalRun(case_id='test', repeat=1, method='agent', expected=expected, report=report)
    summary = summarize([row('inconclusive', 'inconclusive', 'api_error'),
                         row('contradicted', 'supported', 'submitted'),
                         row('supported', 'inconclusive', 'submitted'),
                         row('inconclusive', 'inconclusive', 'submitted')])['agent']
    assert summary['accuracy'] == .25
    assert summary['execution_failures'] == 1
    assert summary['unsupported_approvals'] == 1
    assert summary['unnecessary_abstentions'] == 1
    assert summary['confusion']['inconclusive']['execution_failure'] == 1


def test_dataset_all_cases_and_repeats():
    client = FakeClient(status='inconclusive', ids=())
    runs = run_evaluation(DATA / 'evaluation.json', client, methods=('all_context',), repeats=2)
    assert len(runs) == 12
    assert len({r.case_id for r in runs}) == 6
    for request in client.requests:
        payload = json.loads(request['input'][0]['content'])
        assert set(payload) == {'comparison', 'records'}
        assert 'expected' not in payload


def test_dataset_limit():
    runs = run_evaluation(DATA / 'evaluation.json', FakeClient(), methods=('fixed_retrieval',), limit=1)
    assert len(runs) == 1


def test_agent_versions_select_distinct_policies(monkeypatch):
    from floorplan_agent import evaluation
    policies = []

    def fake_investigate(comparison, evidence, client, **kwargs):
        policies.append(kwargs['policy'])
        return one_shot(comparison, evidence, FakeClient(), method='all_context')

    monkeypatch.setattr(evaluation, 'investigate', fake_investigate)
    runs = run_evaluation(DATA / 'evaluation.json', None,
                          methods=('agent_v1', 'agent'), limit=1)
    assert policies == ['v1', 'v2']
    assert set(summarize(runs)) == {'agent_v1', 'agent'}
