import json
from pathlib import Path

import pytest

from floorplan_agent.detector import compare_plans
from floorplan_agent.evaluation import Dataset, fixed_records
from floorplan_agent.evidence import load_evidence
from floorplan_agent.models import load_plan
from floorplan_agent.scale_cases import generate

DATA = Path(__file__).resolve().parents[1] / 'data'


def test_scale_preserves_labels_and_geometry(tmp_path):
    path = generate(DATA / 'evaluation.json', tmp_path, (0, 10))
    dataset = Dataset.model_validate_json(path.read_text())
    original = Dataset.model_validate_json((DATA / 'evaluation.json').read_text())
    assert len(dataset.cases) == 12
    for i, case in enumerate(original.cases):
        small, large = dataset.cases[2*i:2*i+2]
        assert small.expected == large.expected == case.expected
        comparison = compare_plans(load_plan(tmp_path / large.preliminary), load_plan(tmp_path / large.detailed))
        a = load_evidence(tmp_path / small.evidence)
        b = load_evidence(tmp_path / large.evidence)
        assert len(b.records) == len(a.records) + 10
        assert b.records[:len(a.records)] == a.records
        assert fixed_records(comparison, a) == fixed_records(comparison, b)


def test_scale_reproducible(tmp_path):
    first = generate(DATA / 'evaluation.json', tmp_path / 'a', (5,), 42)
    second = generate(DATA / 'evaluation.json', tmp_path / 'b', (5,), 42)
    case = Dataset.model_validate_json(first.read_text()).cases[0]
    assert (first.parent / case.evidence).read_bytes() == (second.parent / case.evidence).read_bytes()


@pytest.mark.parametrize('counts', [(), (-1,), (1, 1), (5001,)])
def test_invalid_counts(tmp_path, counts):
    with pytest.raises(ValueError):
        generate(DATA / 'evaluation.json', tmp_path, counts)


def test_validation_geometry():
    dataset = Dataset.model_validate_json((DATA / 'evaluation_validation.json').read_text())
    results = []
    for case in dataset.cases:
        a, b = load_plan(DATA / case.preliminary), load_plan(DATA / case.detailed)
        evidence = load_evidence(DATA / case.evidence, a.property_id)
        comparison = compare_plans(a, b)
        assert a.property_id == 'synthetic-002' and evidence.records
        results.append(comparison)
    shifted, merged, split = results
    assert not shifted.room_changes
    assert [s.kind for s in shifted.segment_changes] == ['door_removed', 'door_added']
    assert [c.kind for c in merged.room_changes] == ['merged']
    assert [c.kind for c in split.room_changes] == ['split']
