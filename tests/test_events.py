"""Offline tests of durable queue, job lifecycle and worker integration."""
from pathlib import Path

import pytest

from floorplan_agent.events import EventQueue, FloorPlanUpdated, process_one
from floorplan_agent.evidence import load_evidence
from floorplan_agent.models import load_plan
from floorplan_agent.obligations import investigate_obligations
from test_obligations_v41 import V41Client, findings_only

CASE = Path(__file__).resolve().parents[1] / 'data/cases/added_partition'


@pytest.fixture
def event():
    return FloorPlanUpdated(before=load_plan(CASE/'preliminary.json'),
                            after=load_plan(CASE/'detailed.json'),
                            evidence=load_evidence(CASE/'evidence_remote_clue.json'))


def test_publish_is_idempotent_and_durable(tmp_path,event):
    path = tmp_path/'events.sqlite3'
    queue = EventQueue(path)
    id, inserted = queue.publish(event)
    assert inserted
    reopened = EventQueue(path)
    assert reopened.publish(event) == (id,False)
    assert len(reopened.list()) == 1
    assert reopened.get(id)['state'] == 'queued'


def test_changed_input_creates_distinct_event(tmp_path,event):
    queue = EventQueue(tmp_path/'events.sqlite3')
    other = event.model_copy(update={'evidence':load_evidence(CASE/'evidence_ambiguous.json')})
    assert queue.publish(event)[0] != queue.publish(other)[0]
    assert len(queue.list()) == 2


def test_atomic_claim_and_immutable_payload(tmp_path,event):
    path = tmp_path/'events.sqlite3'
    queue = EventQueue(path)
    id,_ = queue.publish(event)
    claimed, attempt, payload = queue.claim()
    assert claimed == id and attempt == 1
    assert FloorPlanUpdated.model_validate_json(payload) == event
    assert EventQueue(path).claim() is None


def test_worker_runs_actual_orchestration_and_persists_report(tmp_path,event):
    path = tmp_path/'events.sqlite3'
    queue = EventQueue(path)
    id,_ = queue.publish(event)
    client = V41Client(findings_only)
    job = process_one(queue,client)
    assert job['state'] == 'succeeded' and job['attempts'] == 1
    assert job['report']['status'] == 'supported'
    assert job['report']['requests'] == 1
    assert EventQueue(path).get(id) == job
    assert queue.publish(event) == (id,False)
    assert process_one(queue,client) is None
    assert len(client.requests) == 1


def test_no_change_event_needs_no_model(tmp_path,event):
    queue = EventQueue(tmp_path/'events.sqlite3')
    id,_ = queue.publish(event.model_copy(update={'after':event.before}))
    job = process_one(queue,None)
    assert job['event_id'] == id and job['state'] == 'succeeded'
    assert job['report']['status'] == 'no_changes' and job['report']['requests'] == 0


def test_failure_requires_explicit_retry(tmp_path,event):
    queue = EventQueue(tmp_path/'events.sqlite3')
    id,_ = queue.publish(event)
    def broken(*args,**kwargs):
        raise RuntimeError('secret detail')
    job = process_one(queue,None,runner=broken)
    assert job['state'] == 'failed' and job['error'] == 'RuntimeError'
    assert process_one(queue,None,runner=broken) is None
    assert queue.retry(id)
    assert not queue.retry(id)
    job = process_one(queue,V41Client(findings_only))
    assert job['state'] == 'succeeded' and job['attempts'] == 2


def test_unsuccessful_investigation_report_is_retained(tmp_path,event):
    queue = EventQueue(tmp_path/'events.sqlite3')
    queue.publish(event.model_copy(update={'max_rounds':1}))
    job = process_one(queue,V41Client(lambda s:{'findings':[]}))
    assert job['state'] == 'failed'
    assert job['error'] == 'round_limit' and job['report']['status'] == 'inconclusive'


def test_interrupted_job_recovery_rejects_stale_result(tmp_path,event):
    queue = EventQueue(tmp_path/'events.sqlite3')
    id,_ = queue.publish(event)
    _,attempt,_ = queue.claim()
    assert not queue.retry(id)
    assert queue.recover(id) and queue.retry(id)
    _,next_attempt,_ = queue.claim()
    assert next_attempt == attempt+1
    assert not queue.finish(id,attempt,report='{}')
    assert queue.finish(id,next_attempt,error='test')
    assert queue.get(id)['state'] == 'failed'


def test_reject_cross_property_event(event):
    with pytest.raises(ValueError,match='same property'):
        FloorPlanUpdated(before=event.before,after=event.after,
                         evidence=event.evidence.model_copy(update={'property_id':'other'}))
