"""Offline regression tests for obligation tracking, not LLM semantic accuracy."""
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from openai import OpenAIError

from floorplan_agent.detector import compare_plans
from floorplan_agent.evaluation import EvalRun, exposed_evidence, summarize
from floorplan_agent.evidence import load_evidence
from floorplan_agent.models import load_plan
from floorplan_agent.obligations import initial_coverage, investigate_obligations

DATA = Path(__file__).resolve().parents[1] / 'data/cases'
CASE = DATA / 'added_partition'


class Client:
    def __init__(self, *steps):
        self.steps = iter(steps)
        self.requests = []
        self.responses = SimpleNamespace(create=self.create)

    def create(self, **kwargs):
        state = json.loads(kwargs['input'][0]['content'])
        self.requests.append(state)
        step = next(self.steps)
        if isinstance(step, Exception):
            raise step
        args = step(state) if callable(step) else step
        return SimpleNamespace(status='completed',
                               output=[SimpleNamespace(type='function_call',
                                      name='assess_and_extract_leads', arguments=json.dumps(args))],
                               usage=SimpleNamespace(input_tokens=10, output_tokens=5))


def assessment(state, *, known=True, lead=None):
    records = {r['id'] for r in state['inspected_records']}
    findings = []
    for id in state['changes']:
        citation = 'e04' if id == 'segment-2' and 'e04' in records else 'e01'
        confirmed = known and citation in records and (id != 'segment-2' or 'e04' in records)
        findings.append(dict(change_id=id, assessment='confirmed' if confirmed else 'unknown',
                             evidence_ids=[citation] if confirmed else [], reason='Scripted assessment'))
    reviews = [dict(evidence_id=id, leads=[lead] if id == 'e01' and lead else [])
               for id in state['unreviewed_ids']]
    return dict(findings=findings, reviews=reviews)


def clue():
    return dict(change_id='segment-2',
                quote='A separate inspection note at the kitchen worktop (x=1, y=1) records whether the doorway was confirmed.',
                bounds=dict(min_x=1, min_y=1, max_x=1, max_y=1), source='site_note')


@pytest.fixture
def case():
    return (load_plan(CASE/'preliminary.json'), load_plan(CASE/'detailed.json'),
            load_evidence(CASE/'evidence_remote_clue.json'))


def test_remote_lead_prevents_premature_completion(case):
    client = Client(lambda s: assessment(s, lead=clue()), assessment)
    report = investigate_obligations(*case, client)
    assert report.status == 'supported' and report.completion == 'complete'
    assert report.requests == 2 and 'e04' in report.exposed_ids
    assert report.pending_ids == ()
    assert 'e04' not in {r['id'] for r in client.requests[0]['inspected_records']}
    assert 'e04' in client.requests[1]['unreviewed_ids']
    assert [t.tool for t in report.trace].count('follow_lead') == 1
    assert any(t.tool == 'submission_deferred' for t in report.trace)


def test_registered_lead_at_budget_limit(case):
    report = investigate_obligations(*case, Client(lambda s: assessment(s, lead=clue())), max_rounds=1)
    assert report.termination == 'round_limit' and report.completion == 'budget_exhausted'
    assert report.status == 'inconclusive' and 'e04' in report.pending_ids
    assert 'e04' not in report.exposed_ids


def test_relocated_door_covers_both_segments():
    root = DATA/'door_and_merge'
    a,b = load_plan(root/'original.json'), load_plan(root/'door_shifted.json')
    store = load_evidence(root/'evidence_door_shifted.json')
    coverage = initial_coverage(compare_plans(a,b), a,b,store)
    assert coverage == {'segment-1': ('a01',), 'segment-2': ('a02',)}
    client = Client(lambda s: {'findings': [
        dict(change_id=id, assessment='confirmed', evidence_ids=[eid], reason='Scripted')
        for id,eid in zip(s['changes'], ('a01','a02'), strict=True)],
        'reviews': [dict(evidence_id=id, leads=[]) for id in s['unreviewed_ids']]})
    report = investigate_obligations(a,b,store,client)
    assert report.status == 'supported' and report.requests == 1
    assert set(report.exposed_ids) == {'a01','a02'}


def test_small_context_fallback(case):
    report = investigate_obligations(*case, Client(assessment), strategy='small_context')
    assert report.route == 'all_context_small' and report.requests == 1
    assert report.status == 'supported' and 'e04' in report.exposed_ids


def test_large_context_fallback_and_batch_limit(case):
    a,b,store = case
    records = tuple(store.records[0].model_copy(update={'id': f'noise-{i:02}'}) for i in range(20))
    store = store.model_copy(update={'records': store.records + records})
    client = Client(assessment, assessment, assessment, assessment)
    report = investigate_obligations(a,b,store,client,strategy='small_context')
    assert report.route == 'local_coverage'
    assert all(len(s['unreviewed_ids']) <= 8 for s in client.requests)
    assert len(report.exposed_ids) == 22
    assert report.requests == 3 and not report.pending_ids


def test_unknown_without_leads_can_finish(case):
    a,b,_ = case
    store = load_evidence(CASE/'evidence_ambiguous.json')
    report = investigate_obligations(a,b,store,Client(lambda s: assessment(s, known=False)))
    assert report.status == 'inconclusive' and report.completion == 'complete'
    assert report.requests == 1


@pytest.mark.parametrize('bad', ['quote', 'change', 'missing_review', 'duplicate_review'])
def test_invalid_assessment_rejected(case,bad):
    def invalid(s):
        lead = clue()
        if bad == 'quote':
            lead['quote'] = 'fabricated quote'
        elif bad == 'change':
            lead['change_id'] = 'imaginary'
        args = assessment(s, lead=lead)
        if bad == 'missing_review':
            args['reviews'].pop()
        elif bad == 'duplicate_review':
            args['reviews'].append(args['reviews'][0])
        return args
    client = Client(invalid, lambda s: assessment(s, lead=clue()), assessment)
    report = investigate_obligations(*case, client)
    assert report.status == 'supported'
    assert any('error' in t.result for t in report.trace)
    assert report.requests == 3


def test_duplicate_lead_not_reexecuted(case):
    def doubled(s):
        args = assessment(s, lead=clue())
        args['reviews'][0]['leads'].append(clue())
        return args
    report = investigate_obligations(*case, Client(doubled, assessment))
    assert len(report.lead_log) == 1 and report.requests == 2


def test_no_local_evidence(case):
    a,b,_ = case
    store = load_evidence(CASE/'evidence_missing.json')
    report = investigate_obligations(a,b,store,Client(assessment))
    assert report.status == 'inconclusive' and report.requests == 1
    assert not report.exposed_ids


def test_api_error(case):
    report = investigate_obligations(*case, Client(OpenAIError('private')))
    assert report.termination == 'api_error'
    assert 'private' not in report.explanation


def test_no_changes(case):
    a,_,store = case
    report = investigate_obligations(a,a,store,None)
    assert report.status == 'no_changes' and report.requests == 0


def test_evidence_recall(case):
    report = investigate_obligations(*case, Client(lambda s: assessment(s,lead=clue()),assessment))
    run = EvalRun(case_id='test',repeat=1,method='obligation',expected='supported',
                  report=report,gold_evidence_ids=('e01','e02','e04'))
    assert run.evidence_recall == 1
    assert summarize([run])['obligation']['mean_evidence_recall'] == 1
    assert isinstance(EvalRun.model_validate(run.model_dump()).report,type(report))
    assert set(exposed_evidence(report)) >= {'e01','e02','e04'}
    assert run.model_copy(update={'gold_evidence_ids': ()}).evidence_recall is None


def test_invalid_last_assessment_preserves_unreviewed_obligations(case):
    def invalid(s):
        args = assessment(s)
        args['reviews'] = []
        return args
    report = investigate_obligations(*case, Client(invalid), max_rounds=1)
    assert report.termination == 'round_limit'
    assert report.completion == 'budget_exhausted'
    assert set(report.unreviewed_ids) == {'e01', 'e02'}
    assert report.pending_ids == ()
