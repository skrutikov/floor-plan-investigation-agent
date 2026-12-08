from pathlib import Path

import pytest
from pydantic import ValidationError

from floorplan_agent.evidence import Bounds, EvidenceStore, load_evidence

CASE = Path(__file__).resolve().parents[1] / 'data/cases/added_partition'
TARGET = Bounds(min_x=4, min_y=2, max_x=4, max_y=6)


@pytest.mark.parametrize('scenario', ['supported', 'contradicted', 'ambiguous'])
def test_spatial_search(scenario):
    store = load_evidence(CASE / f'evidence_{scenario}.json', 'synthetic-001')
    hits = store.search(TARGET)
    assert [r.id for r in hits] == ['e01', 'e02']
    assert all('observation' not in r.model_dump() for r in hits)
    assert store.get('e01').observation


def test_margin_and_filter():
    store = load_evidence(CASE / 'evidence_supported.json')
    point = Bounds(min_x=3, min_y=5, max_x=3, max_y=5)
    assert not store.search(point)
    assert [r.id for r in store.search(point, .5)] == ['e01']
    assert not store.search(TARGET, source='site_note')


def test_unknown_id_and_wrong_property():
    store = load_evidence(CASE / 'evidence_supported.json')
    with pytest.raises(KeyError):
        store.get('missing')
    with pytest.raises(ValueError, match='same property'):
        load_evidence(CASE / 'evidence_supported.json', 'other')


@pytest.mark.parametrize('margin', [-1, float('inf'), float('nan')])
def test_invalid_margin(margin):
    with pytest.raises(ValueError):
        load_evidence(CASE / 'evidence_supported.json').search(TARGET, margin)


def test_invalid_bounds():
    with pytest.raises(ValidationError):
        Bounds(min_x=5, min_y=0, max_x=4, max_y=6)


def test_duplicate_ids():
    store = load_evidence(CASE / 'evidence_supported.json')
    with pytest.raises(ValidationError):
        EvidenceStore(property_id=store.property_id, records=(store.records[0], store.records[0]))
