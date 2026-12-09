"""Scripted orchestration tests; no live API requests."""
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from openai import OpenAIError

from floorplan_agent.detector import compare_plans
from floorplan_agent.evidence import Evidence, load_evidence
from floorplan_agent.hybrid import (Finding, Submission, aggregate_status, changes_for,
                                   investigate_v3, validate_findings)
from floorplan_agent.models import load_plan

CASE = Path(__file__).resolve().parents[1] / 'data/cases/added_partition'


class Client:
    def __init__(self, *calls):
        self.calls = iter(calls)
        self.requests = []
        self.responses = SimpleNamespace(create=self.create)

    def create(self, **kwargs):
        self.requests.append(kwargs)
        call = next(self.calls)
        if isinstance(call, Exception):
            raise call
        return SimpleNamespace(status='completed', output=[call],
                               usage=SimpleNamespace(input_tokens=10, output_tokens=5))


def call(name, args):
    return SimpleNamespace(type='function_call', name=name, arguments=json.dumps(args))


def search(offset=0, *, remote=False, broad=False):
    bounds = (0, 0, 6, 6) if broad else (1, 1, 1, 1) if remote else (4, 2, 4, 6)
    return call('search_evidence', dict(zip(('min_x', 'min_y', 'max_x', 'max_y'), bounds),
                                       margin=0, source=None, offset=offset))


def inspect(*ids):
    return call('inspect_batch', {'evidence_ids': ids})


def submit(states=('confirmed', 'confirmed', 'confirmed'), ids=(('e01',), ('e01',), ('e02',))):
    return call('submit_findings', {'findings': [
        dict(change_id=change, assessment=state, evidence_ids=citations, reason='Scripted finding')
        for change, state, citations in zip(('room-1', 'segment-1', 'segment-2'), states, ids, strict=True)]})


@pytest.fixture
def case():
    comparison = compare_plans(load_plan(CASE / 'preliminary.json'), load_plan(CASE / 'detailed.json'))
    return comparison, load_evidence(CASE / 'evidence_supported.json')


def test_fixed_route(case):
    client = Client(submit())
    report = investigate_v3(*case, client)
    assert report.status == 'supported' and report.route == 'fixed_only'
    assert report.requests == 1 and len(report.findings) == 3
    assert report.input_tokens == 10 and report.output_tokens == 5
    snapshot = json.loads(client.requests[0]['input'][0]['content'])
    assert {r['id'] for r in snapshot['inspected_records']} == {'e01', 'e02'}
    assert [t['name'] for t in client.requests[0]['tools']] == ['submit_findings']


def test_escalation_reuses_evidence(case):
    comparison, _ = case
    store = load_evidence(CASE / 'evidence_remote_clue.json')
    client = Client(submit(('confirmed', 'confirmed', 'unknown')), search(remote=True),
                    inspect('e04'), submit(ids=(('e01',), ('e01',), ('e04',))))
    report = investigate_v3(comparison, store, client)
    assert report.route == 'escalated' and report.status == 'supported'
    assert report.requests == 4 and report.input_tokens == 40
    state = json.loads(client.requests[1]['input'][0]['content'])
    assert len(state['prior_findings']) == 3
    assert {r['id'] for r in state['inspected_records']} == {'e01', 'e02'}
    assert report.evidence_ids == ('e01', 'e04')


def test_adaptive_batch_and_compact_state(case):
    client = Client(search(), inspect('e01', 'e02'), submit())
    report = investigate_v3(*case, client, strategy='agent_v3')
    assert report.requests == 3 and report.status == 'supported'
    for req in client.requests:
        assert len(req['input']) == 1
    state = json.loads(client.requests[-1]['input'][0]['content'])
    assert state['unread_candidates'] == []
    assert len(state['inspected_records']) == 2
    assert 'records' not in state['search_log'][0]
    assert len(state['search_log']) == 1


def test_pagination_bound(case):
    comparison, store = case
    records = tuple(store.records[0].model_copy(update={'id': f'noise-{i:02}'}) for i in range(25))
    store = store.model_copy(update={'records': store.records + records})
    client = Client(search(broad=True), search(8, broad=True), submit(('unknown',)*3, ((),)*3))
    report = investigate_v3(comparison, store, client, strategy='agent_v3')
    assert len(report.trace[0].result['records']) == 8
    assert report.trace[0].result['total'] == 28
    assert report.trace[1].result['next_offset'] == 16
    state = json.loads(client.requests[-1]['input'][0]['content'])
    assert len(state['unread_candidates']) == 16
    assert not state['inspected_records']


def test_duplicate_page_and_unknown_inspection(case):
    client = Client(search(), search(), inspect('e03'), submit(('unknown',)*3, ((),)*3))
    report = investigate_v3(*case, client, strategy='agent_v3')
    assert 'error' in report.trace[1].result and 'error' in report.trace[2].result
    assert report.status == 'inconclusive'


def test_budget_reserved_across_phases(case):
    client = Client(submit(('unknown',)*3), submit(('unknown',)*3))
    report = investigate_v3(*case, client, max_rounds=2)
    assert report.route == 'escalated' and report.requests == 2
    assert [t['name'] for t in client.requests[-1]['tools']] == ['submit_findings']


def test_no_local_records_routes_adaptive(case):
    comparison, _ = case
    store = load_evidence(CASE / 'evidence_missing.json')
    report = investigate_v3(comparison, store, Client(submit(('unknown',)*3, ((),)*3)))
    assert report.route == 'adaptive' and report.requests == 1
    assert report.trace[0].result['reason'] == 'no_local_records'


def test_large_local_result_routes_adaptive(case):
    comparison, store = case
    records = tuple(store.records[0].model_copy(update={'id': f'extra-{i}'}) for i in range(10))
    store = store.model_copy(update={'records': store.records + records})
    client = Client(submit(('unknown',)*3, ((),)*3))
    report = investigate_v3(comparison, store, client)
    assert report.route == 'adaptive'
    assert report.trace[0].result['reason'] == 'local_result_too_large'
    assert not json.loads(client.requests[0]['input'][0]['content'])['inspected_records']


@pytest.mark.parametrize('states,status', [
    (('confirmed',)*3, 'supported'),
    (('confirmed', 'unknown', 'confirmed'), 'inconclusive'),
    (('confirmed', 'unknown', 'contradicted'), 'contradicted')])
def test_aggregation(states, status):
    args = Submission.model_validate_json(submit(states).arguments)
    assert aggregate_status(args.findings) == status


@pytest.mark.parametrize('problem', ['missing', 'duplicate', 'unread', 'no_citation'])
def test_finding_validation(case, problem):
    changes = changes_for(case[0])
    findings = list(Submission.model_validate_json(submit().arguments).findings)
    if problem == 'missing':
        findings.pop()
    elif problem == 'duplicate':
        findings[-1] = findings[0]
    elif problem == 'unread':
        findings[-1] = findings[-1].model_copy(update={'evidence_ids': ('e99',)})
    else:
        findings[-1] = findings[-1].model_copy(update={'evidence_ids': ()})
    with pytest.raises(ValueError):
        validate_findings(Submission(findings=findings), changes, {'e01', 'e02'})


def test_api_failure(case):
    report = investigate_v3(*case, Client(OpenAIError('private')))
    assert report.termination == 'api_error' and report.status == 'inconclusive'
    assert 'private' not in report.explanation


def test_no_changes(case):
    plan = load_plan(CASE / 'preliminary.json')
    report = investigate_v3(compare_plans(plan, plan), case[1], None)
    assert report.status == 'no_changes' and report.requests == 0


def test_evaluation_serializes_findings(case):
    from floorplan_agent.evaluation import EvalRun, summarize
    report = investigate_v3(*case, Client(submit()))
    run = EvalRun(case_id='test', repeat=1, method='hybrid', expected='supported', report=report)
    data = run.model_dump(mode='json')
    assert len(data['report']['findings']) == 3
    assert summarize([run])['hybrid']['routes'] == {'fixed_only': 1}
    assert EvalRun.model_validate(data).report.route == 'fixed_only'
