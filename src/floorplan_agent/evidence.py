"""Read-only retrieval of independent, spatially indexed synthetic observations."""
import argparse
import json
from pathlib import Path
from typing import Literal, Self

from pydantic import Field, FiniteFloat, model_validator
from shapely.geometry import LineString, Point, box

from .models import Model


class Bounds(Model):
    min_x: FiniteFloat
    min_y: FiniteFloat
    max_x: FiniteFloat
    max_y: FiniteFloat

    @model_validator(mode='after')
    def ordered(self) -> Self:
        if self.min_x > self.max_x or self.min_y > self.max_y:
            raise ValueError('Bounds must be ordered')
        return self

    @property
    def geometry(self):
        start = (self.min_x, self.min_y)
        end = (self.max_x, self.max_y)
        if start == end:
            return Point(start)
        if self.min_x == self.max_x or self.min_y == self.max_y:
            return LineString([start, end])
        return box(*start, *end)


class EvidenceMetadata(Model):
    id: str = Field(min_length=1)
    source: Literal['photo_observation', 'site_note']
    title: str = Field(min_length=1)
    bounds: Bounds
    synthetic: Literal[True] = True


class Evidence(EvidenceMetadata):
    observation: str = Field(min_length=1)


class EvidenceStore(Model):
    property_id: str = Field(min_length=1)
    records: tuple[Evidence, ...]

    @model_validator(mode='after')
    def unique_ids(self) -> Self:
        if len({r.id for r in self.records}) != len(self.records):
            raise ValueError('Duplicate evidence IDs')
        return self

    def search(self, bounds: Bounds, margin: float = 0.0,
               source: Literal['photo_observation', 'site_note'] | None = None
               ) -> tuple[EvidenceMetadata, ...]:
        """List metadata only; coverage distance is not evidence confidence."""
        import math
        if not math.isfinite(margin) or margin < 0:
            raise ValueError('Margin must be finite and nonnegative')
        region = bounds.geometry
        hits = [r for r in self.records if (source is None or r.source == source)
                and region.distance(r.bounds.geometry) <= margin]
        return tuple(EvidenceMetadata.model_validate(r.model_dump(exclude={'observation'}))
                     for r in sorted(hits, key=lambda r: (region.distance(r.bounds.geometry), r.id)))

    def get(self, evidence_id: str) -> Evidence:
        for record in self.records:
            if record.id == evidence_id:
                return record
        raise KeyError(evidence_id)


def load_evidence(path: str | Path, property_id: str | None = None) -> EvidenceStore:
    store = EvidenceStore.model_validate_json(Path(path).read_text(encoding='utf-8'))
    if property_id is not None and store.property_id != property_id:
        raise ValueError('Evidence must describe the same property')
    return store


def main() -> None:
    parser = argparse.ArgumentParser(description='Search or inspect independent evidence.')
    parser.add_argument('evidence')
    parser.add_argument('--property-id')
    query = parser.add_mutually_exclusive_group(required=True)
    query.add_argument('--bounds', type=float, nargs=4, metavar=('MIN_X', 'MIN_Y', 'MAX_X', 'MAX_Y'))
    query.add_argument('--inspect')
    parser.add_argument('--margin', type=float, default=0.0)
    parser.add_argument('--source', choices=['photo_observation', 'site_note'])
    args = parser.parse_args()
    store = load_evidence(args.evidence, args.property_id)
    if args.inspect is not None:
        try:
            record = store.get(args.inspect)
        except KeyError:
            parser.error(f'Unknown evidence ID: {args.inspect}')
        print(record.model_dump_json(indent=2))
    else:
        bounds = Bounds(**dict(zip(('min_x', 'min_y', 'max_x', 'max_y'), args.bounds, strict=True)))
        print(json.dumps([r.model_dump(mode='json') for r in store.search(bounds, args.margin, args.source)], indent=2))


if __name__ == '__main__':
    main()
