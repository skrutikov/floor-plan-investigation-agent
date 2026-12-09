"""Local durable event queue and single-job investigation worker."""
import argparse
import hashlib
import json
import os
import sqlite3
import time
from contextlib import closing
from pathlib import Path
from typing import Literal

from pydantic import Field, model_validator

from .agent import DEFAULT_MODEL
from .evidence import EvidenceStore, load_evidence
from .models import FloorPlan, Model, load_plan
from .obligations import investigate_obligations


class FloorPlanUpdated(Model):
    kind: Literal['floor_plan_updated'] = 'floor_plan_updated'
    before: FloorPlan
    after: FloorPlan
    evidence: EvidenceStore
    strategy: Literal['obligation_v41', 'small_context_v41'] = 'small_context_v41'
    model: str = Field(default=DEFAULT_MODEL, min_length=1)
    max_rounds: int = Field(default=8, ge=1, le=20)

    @model_validator(mode='after')
    def same_property(self):
        if len({self.before.property_id, self.after.property_id, self.evidence.property_id}) != 1:
            raise ValueError('Plans and evidence must describe the same property')
        return self

    def canonical_json(self):
        return json.dumps(self.model_dump(mode='json'), sort_keys=True,
                          separators=(',', ':'), ensure_ascii=False)

    @property
    def event_id(self):
        return hashlib.sha256(self.canonical_json().encode('utf-8')).hexdigest()


class EventQueue:
    """SQLite stores immutable inputs and job results; no network broker needed."""
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self.connect()) as db, db:
            db.execute('''CREATE TABLE IF NOT EXISTS jobs (
                event_id TEXT PRIMARY KEY, payload TEXT NOT NULL,
                state TEXT NOT NULL CHECK(state IN ('queued','running','succeeded','failed')),
                attempts INTEGER NOT NULL DEFAULT 0,
                report TEXT, error TEXT,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )''')

    def connect(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        return db

    def publish(self, event: FloorPlanUpdated):
        with closing(self.connect()) as db, db:
            cursor = db.execute(
                "INSERT INTO jobs(event_id,payload,state) VALUES (?,?,'queued') ON CONFLICT(event_id) DO NOTHING",
                (event.event_id, event.canonical_json()))
            return event.event_id, cursor.rowcount == 1

    def claim(self):
        """Atomically reserve one queued job. No database lock during an API call."""
        with closing(self.connect()) as db, db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute("SELECT event_id,payload,attempts FROM jobs WHERE state='queued' ORDER BY rowid LIMIT 1").fetchone()
            if row is None:
                return None
            attempt = row['attempts'] + 1
            db.execute("UPDATE jobs SET state='running',attempts=?,updated_at=CURRENT_TIMESTAMP WHERE event_id=?",
                       (attempt, row['event_id']))
            return row['event_id'], attempt, row['payload']

    def finish(self, event_id, attempt, *, report=None, error=None):
        state = 'failed' if error is not None else 'succeeded'
        with closing(self.connect()) as db, db:
            cursor = db.execute(
                """UPDATE jobs SET state=?,report=?,error=?,updated_at=CURRENT_TIMESTAMP
                   WHERE event_id=? AND state='running' AND attempts=?""",
                (state, report, error, event_id, attempt))
            return cursor.rowcount == 1

    def retry(self, event_id):
        """Explicit retry, never automatically repeat a potentially billed request."""
        with closing(self.connect()) as db, db:
            cursor = db.execute(
                """UPDATE jobs SET state='queued',report=NULL,error=NULL,updated_at=CURRENT_TIMESTAMP
                   WHERE event_id=? AND state='failed'""", (event_id,))
            return cursor.rowcount == 1

    def recover(self, event_id):
        """Operator must verify that the previous worker is stopped."""
        with closing(self.connect()) as db, db:
            cursor = db.execute(
                """UPDATE jobs SET state='failed',error='Interrupted worker; manual recovery',
                   updated_at=CURRENT_TIMESTAMP WHERE event_id=? AND state='running'""",
                (event_id,))
            return cursor.rowcount == 1

    def get(self, event_id):
        with closing(self.connect()) as db:
            row = db.execute("SELECT * FROM jobs WHERE event_id=?", (event_id,)).fetchone()
            if row is None:
                return None
            result = dict(row)
            result.pop('payload')
            if result['report'] is not None:
                result['report'] = json.loads(result['report'])
            return result

    def list(self):
        with closing(self.connect()) as db:
            return [dict(row) for row in db.execute(
                "SELECT event_id,state,attempts,error,created_at,updated_at FROM jobs ORDER BY rowid")]


def process_one(queue: EventQueue, client, *, runner=investigate_obligations):
    """Consume one event. Reports (including failures) are persisted transactionally."""
    claimed = queue.claim()
    if claimed is None:
        return None
    event_id, attempt, payload = claimed
    try:
        event = FloorPlanUpdated.model_validate_json(payload)
        report = runner(event.before, event.after, event.evidence, client,
                        strategy=event.strategy, model=event.model, max_rounds=event.max_rounds)
        serialized = report.model_dump_json()
        error = None if report.termination in ('submitted', 'no_changes') else report.termination
    except Exception as exc:
        # Do not log arbitrary exception text which may include sensitive inputs.
        serialized = None
        error = type(exc).__name__
    if not queue.finish(event_id, attempt, report=serialized, error=error):
        raise RuntimeError('Job claim was superseded; result not persisted')
    return queue.get(event_id)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--db', type=Path, default=Path('output/events.sqlite3'))
    commands = parser.add_subparsers(dest='command', required=True)
    publish = commands.add_parser('publish', help='Publish an immutable floor-plan update')
    publish.add_argument('preliminary')
    publish.add_argument('detailed')
    publish.add_argument('evidence')
    publish.add_argument('--strategy', choices=['obligation_v41','small_context_v41'], default='small_context_v41')
    publish.add_argument('--model', default=os.getenv('OPENAI_MODEL', DEFAULT_MODEL))
    publish.add_argument('--max-rounds', type=int, choices=range(1,21), default=8, metavar='1..20')
    worker = commands.add_parser('worker', help='Consume queued updates')
    worker.add_argument('--once', action='store_true', help='Process at most one event and exit')
    worker.add_argument('--poll-seconds', type=float, default=1.0)
    commands.add_parser('list')
    for name in ('show','retry','recover'):
        command = commands.add_parser(name)
        command.add_argument('event_id')
        if name == 'recover':
            command.add_argument('--worker-stopped', action='store_true', required=True,
                                 help='Confirm the interrupted worker is no longer running')
    args = parser.parse_args()
    queue = EventQueue(args.db)
    if args.command == 'publish':
        before, after = load_plan(args.preliminary), load_plan(args.detailed)
        event = FloorPlanUpdated(before=before, after=after,
                                 evidence=load_evidence(args.evidence,before.property_id),
                                 strategy=args.strategy, model=args.model, max_rounds=args.max_rounds)
        event_id, inserted = queue.publish(event)
        print(json.dumps({'event_id':event_id,'enqueued':inserted}))
    elif args.command == 'list':
        print(json.dumps(queue.list(),indent=2))
    elif args.command == 'show':
        result = queue.get(args.event_id)
        if result is None:
            parser.error('Unknown event ID')
        print(json.dumps(result,indent=2,ensure_ascii=False))
    elif args.command in ('retry','recover'):
        if not getattr(queue,args.command)(args.event_id):
            parser.error('Unknown event or invalid state transition')
        print(args.command + ': ' + args.event_id)
    else:
        if not 0 < args.poll_seconds <= 60:
            parser.error('Polling interval must be greater than zero and at most 60 seconds')
        if not os.getenv('OPENAI_API_KEY'):
            parser.error('Set OPENAI_API_KEY before starting the worker')
        from openai import OpenAI
        client = OpenAI(timeout=30.0,max_retries=0)
        print(f'Worker listening on {args.db}',flush=True)
        try:
            while True:
                job = process_one(queue,client)
                if job:
                    report = job['report'] or {}
                    print(json.dumps({'event_id':job['event_id'],'state':job['state'],
                                      'status':report.get('status'),'error':job['error']}),flush=True)
                if args.once:
                    return 1 if job and job['state']=='failed' else 0
                if job is None:
                    time.sleep(args.poll_seconds)
        except KeyboardInterrupt:
            print('Worker stopped. Check for interrupted running jobs before retrying.',flush=True)
            return 130
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
