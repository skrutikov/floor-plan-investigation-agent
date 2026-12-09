"""Regression tests for partial acceptance and full-context routing."""
import json
from types import SimpleNamespace

import pytest

from floorplan_agent.obligations import investigate_obligations
from test_obligations import CASE, case, clue, assessment, Client


class V41Client(Client):
    def create(self, **kwargs):
        state = json.loads(kwargs['input'][0]['content'])
        self.requests.append(state)
        step = next(self.steps)
        args = step(state)
        return SimpleNamespace(status='completed',
            output=[SimpleNamespace(type='function_call', name=kwargs['tools'][0]['name'],
                                    arguments=json.dumps(args))],
            usage=SimpleNamespace(input_tokens=10, output_tokens=5))


def make_assessment(state, **kwargs):
    if 'new_records' in state:
        state = {**state, 'inspected_records': state['new_records'] + state['reviewed_records']}
    else:
        state = {**state, 'unreviewed_ids': []}
    return assessment(state, **kwargs)


def findings_only(state):
    return {'findings': make_assessment(state)['findings']}


def test_missing_review_does_not_discard_lead(case):
    def first(s):
        a = make_assessment(s, lead=clue())
        a['reviews'] = [r for r in a['reviews'] if r['evidence_id'] == 'e01']
        return a
    client = V41Client(first, findings_only)
    report = investigate_obligations(*case, client, strategy='obligation_v41')
    assert report.status == 'supported' and report.requests == 2
    assert 'e04' in report.exposed_ids and not report.unreviewed_ids
    assert any(t.tool == 'follow_lead' for t in report.trace)


def test_invalid_findings_do_not_discard_review(case):
    def first(s):
        a = make_assessment(s, lead=clue())
        a['findings'] = []
        return a
    report = investigate_obligations(*case, V41Client(first, findings_only), strategy='obligation_v41')
    assert report.status == 'supported' and report.requests == 2


def test_missing_review_remains_pending(case):
    def first(s):
        a = make_assessment(s)
        a['reviews'] = a['reviews'][:1]
        return a
    report = investigate_obligations(*case, V41Client(first), strategy='obligation_v41', max_rounds=1)
    assert report.termination == 'round_limit' and report.unreviewed_ids == ('e02',)


def test_already_reviewed_records_ignored(case):
    def first(s):
        a = make_assessment(s)
        a['reviews'] = a['reviews'][:1]
        return a
    def second(s):
        assert [r['id'] for r in s['new_records']] == ['e02']
        assert [r['id'] for r in s['reviewed_records']] == ['e01']
        a = make_assessment(s)
        a['reviews'].append({'evidence_id':'e01','leads':[]})
        return a
    report = investigate_obligations(*case, V41Client(first, second), strategy='obligation_v41')
    assert report.completion == 'complete' and report.requests == 2


def test_small_context_no_lead_extraction(case):
    client = V41Client(findings_only)
    report = investigate_obligations(*case, client, strategy='small_context_v41')
    assert report.status == 'supported' and report.requests == 1
    assert not report.lead_log and not report.unreviewed_ids
    assert 'unreviewed_ids' not in client.requests[0]
    assert report.trace[-1].tool == 'submit_findings'


def test_full_context_requires_valid_findings(case):
    client = V41Client(lambda s: {'findings': []}, findings_only)
    report = investigate_obligations(*case, client, strategy='small_context_v41')
    assert report.status == 'supported' and report.requests == 2
