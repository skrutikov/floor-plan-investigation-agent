from pathlib import Path

import pytest

from floorplan_agent.detector import compare_plans
from floorplan_agent.models import FloorPlan, Room, Wall, load_plan

CASE = Path(__file__).resolve().parents[1] / 'data/cases/added_partition'


def room(id, x1, x2, name='Room'):
    return Room(id=id, name=name, polygon=((x1, 0), (x2, 0), (x2, 2), (x1, 2)))


def plan(*rooms, walls=(), revision='test', property_id='test'):
    return FloorPlan(property_id=property_id, revision=revision, units='m', rooms=rooms, walls=walls)


def test_added_partition():
    result = compare_plans(load_plan(CASE / 'preliminary.json'), load_plan(CASE / 'detailed.json'))
    assert result.before_area == result.after_area == 36
    assert (result.before_room_count, result.after_room_count) == (3, 4)
    change, = result.room_changes
    assert change.kind == 'split'
    assert change.before_ids == ('living',)
    assert set(change.after_ids) == {'living', 'office'}
    assert change.before_area == change.after_area == 24
    assert change.footprint_difference == 0
    assert [(s.kind, s.segment_id) for s in result.segment_changes] == [('wall_added', 'new_partition'), ('door_added', 'office_door')]
    assert [s.length for s in result.segment_changes] == pytest.approx([4, .8])


def test_reverse_partition():
    result = compare_plans(load_plan(CASE / 'detailed.json'), load_plan(CASE / 'preliminary.json'))
    assert [c.kind for c in result.room_changes] == ['merged']
    assert [c.kind for c in result.segment_changes] == ['wall_removed', 'door_removed']


def test_identical_and_id_independent():
    a = plan(room('a', 0, 3))
    b = plan(room('new-id', 0, 3))
    assert not compare_plans(a, a).room_changes
    assert not compare_plans(a, b).room_changes


def test_renamed():
    assert compare_plans(plan(room('a', 0, 3)), plan(room('b', 0, 3, 'Office'))).room_changes[0].kind == 'renamed'


def test_reshaped():
    c, = compare_plans(plan(room('a', 0, 3)), plan(room('b', 0, 4))).room_changes
    assert c.kind == 'reshaped'
    assert c.footprint_difference == 2


def test_touching_is_not_overlap():
    c = compare_plans(plan(room('a', 0, 3)), plan(room('b', 3, 6))).room_changes
    assert [x.kind for x in c] == ['removed', 'added']


def test_overlapping_children_not_split():
    c, = compare_plans(plan(room('a', 0, 4)), plan(room('b', 0, 3), room('c', 2, 4))).room_changes
    assert c.kind == 'reconfigured'


def test_incomplete_split_not_classified_as_split():
    c, = compare_plans(plan(room('a', 0, 4)), plan(room('b', 0, 1), room('c', 2, 4))).room_changes
    assert c.kind == 'reconfigured'


def test_many_to_many():
    c, = compare_plans(plan(room('a', 0, 2), room('b', 2, 4)), plan(room('c', 0, 1), room('d', 1, 4))).room_changes
    assert c.kind == 'reconfigured'


def test_wall_representation_independent():
    a = plan(room('a', 0, 3), walls=(Wall(id='w', start=(0, 0), end=(3, 0)),))
    b = plan(room('a', 0, 3), walls=(Wall(id='x', start=(1, 0), end=(0, 0)), Wall(id='y', start=(1, 0), end=(3, 0))))
    assert not compare_plans(a, b).segment_changes


def test_partial_wall_change():
    a = plan(room('a', 0, 3), walls=(Wall(id='w', start=(0, 0), end=(3, 0)),))
    b = plan(room('a', 0, 3), walls=(Wall(id='x', start=(1, 0), end=(3, 0)),))
    c, = compare_plans(a, b).segment_changes
    assert c.kind == 'wall_removed'
    assert c.length == 1


def test_wrong_property():
    with pytest.raises(ValueError, match='same property'):
        compare_plans(plan(room('a', 0, 3)), plan(room('a', 0, 3), property_id='other'))
