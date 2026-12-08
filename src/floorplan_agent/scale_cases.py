"""Generate reproducible evidence-volume stress cases without API requests."""
import argparse
import json
import os
import random
from pathlib import Path

from .evaluation import Dataset
from .evidence import Evidence, EvidenceStore, Bounds, load_evidence


def generate(source: Path, destination: Path, counts: tuple[int, ...], seed: int = 42) -> Path:
    """Add unrelated kitchen/bathroom notes to each development scenario."""
    if not counts or len(set(counts)) != len(counts) or any(n < 0 or n > 5000 for n in counts):
        raise ValueError('Counts must be distinct integers between 0 and 5000')
    source = source.resolve()
    destination = destination.resolve()
    dataset = Dataset.model_validate_json(source.read_text(encoding='utf-8'))
    destination.mkdir(parents=True, exist_ok=True)
    cases = []
    for case in dataset.cases:
        original = load_evidence(source.parent / case.evidence)
        if original.property_id != 'synthetic-001':
            raise ValueError('Scaling currently supports the original partition property only')
        # Generate the same prefix of distractors for all volumes and scenarios.
        rng = random.Random(seed)
        distractors = []
        existing = {record.id for record in original.records}
        for i in range(max(counts)):
            id = f'noise-{i:05d}'
            if id in existing:
                raise ValueError(f'Distractor ID collides with existing evidence: {id}')
            x, y = rng.uniform(2.2, 5.6), rng.uniform(0, .9)
            feature = rng.choice(('floor tiles', 'cabinet handles', 'sink fittings', 'baseboards'))
            distractors.append(Evidence(
                id=id, source='site_note', title=f'Lower-room inspection {i + 1}',
                bounds=Bounds(min_x=x, min_y=y, max_x=x + .2, max_y=y + .2),
                observation=(f'Inspection of {feature} near x={x:.2f}, y={y:.2f}. '
                             'This note covers only the lower-room fixture and provides '
                             'no observation of the proposed upper-room partition or door.')))
        for count in counts:
            store = EvidenceStore(property_id=original.property_id,
                                  records=original.records + tuple(distractors[:count]))
            # Avoid using caller-controlled case IDs as file paths.
            filename = f'case-{len(cases):04d}.json'
            (destination / filename).write_text(store.model_dump_json(indent=2) + '\n', encoding='utf-8')
            cases.append(case.model_copy(update={
                'id': f'{case.id}-noise-{count}',
                'preliminary': os.path.relpath(source.parent / case.preliminary, destination),
                'detailed': os.path.relpath(source.parent / case.detailed, destination),
                'evidence': filename,
                'description': f'{case.description} Added {count} unrelated notes.',
            }))
    path = destination / 'evaluation.json'
    path.write_text(Dataset(cases=tuple(cases)).model_dump_json(indent=2) + '\n', encoding='utf-8')
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, default=Path('data/evaluation.json'))
    parser.add_argument('--destination', type=Path, default=Path('output/scalability'))
    parser.add_argument('--counts', type=int, nargs='+', default=[0, 100])
    parser.add_argument('--seed', type=int, default=42)
    args = parser.parse_args()
    print(generate(args.source, args.destination, tuple(args.counts), args.seed))


if __name__ == '__main__':
    main()
