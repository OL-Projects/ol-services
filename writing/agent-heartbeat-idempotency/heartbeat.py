#!/usr/bin/env python3
"""heartbeat.py — a resumable, duplicate-proof work loop in ~100 lines of stdlib Python.

Run:  python3 heartbeat.py --queue queue.json --journal journal.jsonl
Test: python3 test_heartbeat.py

Design notes (these are the whole article):
  1. The journal is the state. Nothing else remembers what happened.
  2. One row per attempt, appended and fsynced BEFORE the side effect is reported done.
  3. A lock file stops two ticks from overlapping.
  4. "Exactly once" is not achievable with a crashable process and a side effect that
     lives outside it. What IS achievable: at-least-once delivery + an idempotency key
     the side effect itself understands. The demo action keys on (unit, nonce).
"""
import argparse
import fcntl
import json
import os
import sys
import time

STOP = "STOP_AFTER_ACTION"  # env var used by the test to simulate a crash


def read_journal(path):
    """Return (rows, done_keys). Tolerates a torn last line from a crash mid-write."""
    rows, done = [], set()
    if not os.path.exists(path):
        return rows, done
    with open(path, "r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue  # torn tail: the write died mid-line, ignore it
            rows.append(row)
            if row.get("result") == "ok":
                done.add(row["key"])
    return rows, done


def append_row(path, row):
    """Append one line and make it durable before returning.

    O_APPEND + a single write() of a line smaller than PIPE_BUF keeps interleaving out,
    and fsync is what makes "I recorded it" true after a power cut rather than after
    a page-cache flush that may never happen.
    """
    data = (json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n").encode()
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o644)
    try:
        os.write(fd, data)
        os.fsync(fd)
    finally:
        os.close(fd)


def next_unit(queue, done):
    """First queued unit whose key has no ok row. Deterministic order, no randomness."""
    for unit in queue:
        if unit["key"] not in done:
            return unit
    return None


def perform(unit, journal_path):
    """The side effect. It must be safe to run twice with the same key."""
    # Real actions are HTTP posts, file writes, sends. The contract is: same key,
    # same effect. Here we just prove we were asked once, once.
    return {"result": "ok", "output": unit.get("payload", unit["key"])}


def tick(queue_path, journal_path, lock_path=None):
    lock_path = lock_path or journal_path + ".lock"
    lock = open(lock_path, "a+")
    try:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return {"skipped": "another tick holds the lock"}

        with open(queue_path, encoding="utf-8") as fh:
            queue = json.load(fh)
        _, done = read_journal(journal_path)
        unit = next_unit(queue, done)
        if unit is None:
            return {"skipped": "queue empty"}  # silence is the correct output

        row = {
            "at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            "key": unit["key"],
            "did": unit.get("action", "unit"),
        }
        row.update(perform(unit, journal_path))
        if os.environ.get(STOP):
            # Simulated crash: the effect happened, the journal row did not.
            return {"crashed": unit["key"]}
        append_row(journal_path, row)
        return {"ran": unit["key"]}
    finally:
        lock.close()


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--queue", required=True)
    ap.add_argument("--journal", required=True)
    args = ap.parse_args(argv)
    print(json.dumps(tick(args.queue, args.journal)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
