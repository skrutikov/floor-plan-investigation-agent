"""Deterministic, ID-independent comparison of aligned floor plans."""
from typing import Literal

from shapely.ops import unary_union

from .models import FloorPlan, Model, Room

AREA_TOLERANCE = 1e-6  # m²; not a survey accuracy allowance
LENGTH_TOLERANCE = 1e-6  # m


class RoomChange(Model):
    kind: Literal['added', 'removed', 'split', 'merged', 'reshaped', 'renamed', 'reconfigured']
    before_ids: tuple[str, ...]
    after_ids: tuple[str, ...]
    before_area: float
    after_area: float
    footprint_difference: float


class SegmentChange(Model):
    kind: Literal['wall_added', 'wall_removed', 'door_added', 'door_removed']
    segment_id: str
    coordinates: tuple[tuple[float, float], ...]
    length: float


class Comparison(Model):
    property_id: str
    before_revision: str
    after_revision: str
    before_room_count: int
    after_room_count: int
    before_area: float
    after_area: float
    room_changes: tuple[RoomChange, ...]
    segment_changes: tuple[SegmentChange, ...]


def _room_changes(before: tuple[Room, ...], after: tuple[Room, ...]) -> list[RoomChange]:
    # Bipartite graph: connect rooms if their intersection has positive area.
    left = [room.geometry for room in before]
    right = [room.geometry for room in after]
    graph = {('before', i): set() for i in range(len(left))}
    graph.update({('after', j): set() for j in range(len(right))})
    for i, a in enumerate(left):
        for j, b in enumerate(right):
            if a.intersection(b).area > AREA_TOLERANCE:
                graph['before', i].add(('after', j))
                graph['after', j].add(('before', i))

    changes = []
    seen = set()
    for node in graph:
        if node in seen:
            continue
        stack = [node]
        component = set()
        while stack:
            current = stack.pop()
            if current in component:
                continue
            component.add(current)
            stack.extend(graph[current] - component)
        seen.update(component)
        old = [before[i] for side, i in sorted(component) if side == 'before']
        new = [after[i] for side, i in sorted(component) if side == 'after']
        a = unary_union([r.geometry for r in old])
        b = unary_union([r.geometry for r in new])
        difference = a.symmetric_difference(b).area
        # A true split/merge preserves the footprint and has no double-counted area.
        partition = (difference <= AREA_TOLERANCE
                     and sum(r.area for r in old) - a.area <= AREA_TOLERANCE
                     and sum(r.area for r in new) - b.area <= AREA_TOLERANCE)
        if not old:
            kind = 'added'
        elif not new:
            kind = 'removed'
        elif len(old) == len(new) == 1:
            if difference > AREA_TOLERANCE:
                kind = 'reshaped'
            elif old[0].name != new[0].name:
                kind = 'renamed'
            else:
                continue
        elif len(old) == 1 and partition:
            kind = 'split'
        elif len(new) == 1 and partition:
            kind = 'merged'
        else:
            kind = 'reconfigured'
        changes.append(RoomChange(kind=kind, before_ids=tuple(r.id for r in old),
                                  after_ids=tuple(r.id for r in new), before_area=a.area,
                                  after_area=b.area, footprint_difference=difference))
    return changes


def _lines(geometry):
    if geometry.geom_type == 'LineString':
        if geometry.length > LENGTH_TOLERANCE:
            yield geometry
    elif hasattr(geometry, 'geoms'):
        for part in geometry.geoms:
            yield from _lines(part)


def _segment_changes(before, after, element: str) -> list[SegmentChange]:
    changes = []
    for source, target, action in ((before, after, 'removed'), (after, before, 'added')):
        covered = unary_union([segment.geometry for segment in target])
        for segment in source:
            # Set difference ignores endpoint order, IDs, and segment subdivision.
            for part in _lines(segment.geometry.difference(covered)):
                changes.append(SegmentChange(kind=f'{element}_{action}', segment_id=segment.id,
                                             coordinates=tuple(part.coords), length=part.length))
    return changes


def compare_plans(before: FloorPlan, after: FloorPlan) -> Comparison:
    """Report geometric differences, not which revision is correct."""
    if before.property_id != after.property_id:
        raise ValueError('Plans must describe the same property')
    return Comparison(property_id=before.property_id, before_revision=before.revision,
                      after_revision=after.revision, before_room_count=len(before.rooms),
                      after_room_count=len(after.rooms),
                      before_area=unary_union([r.geometry for r in before.rooms]).area,
                      after_area=unary_union([r.geometry for r in after.rooms]).area,
                      room_changes=tuple(_room_changes(before.rooms, after.rooms)),
                      segment_changes=tuple(_segment_changes(before.walls, after.walls, 'wall')
                                            + _segment_changes(before.doors, after.doors, 'door')))
