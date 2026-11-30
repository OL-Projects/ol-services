#!/usr/bin/env python3
"""test_heartbeat.py — proves the four claims the article makes, with no third-party deps.

    python3 test_heartbeat.py      -> 4 passed
"""
import json
import os
import subprocess
import sys
import tempfile

import heartbeat

HERE = os.path.dirname(os.path.abspath(__file__))
UNIT = {"key": "send-day-2", "action": "send_batch", "payload": {"batch": 2}}
QUEUE3 = [UNIT,
          {"key": "probe-seao", "action": "probe"},
          {"key": "price-check", "action": "check"}]


def sandbox(n=3):
    d = tempfile.mkdtemp(prefix="hb-")
    q = os.path.join(d, "queue.json")
    j = os.path.join(d, "journal.jsonl")
    with open(q, "w") as fh:
        json.dump(QUEUE3[:n], fh)
    return d, q, j


def test_one_tick_does_one_unit():
    _, q, j = sandbox()
    out = heartbeat.tick(q, j)
    assert out == {"ran": "send-day-2"}, out
    rows, done = heartbeat.read_journal(j)
    assert len(rows) == 1 and done == {"send-day-2"}


def test_second_tick_never_repeats_an_action():
    _, q, j = sandbox()
    heartbeat.tick(q, j)
    out = heartbeat.tick(q, j)
    assert out == {"ran": "probe-seao"}, out
    rows, _ = heartbeat.read_journal(j)
    assert [r["key"] for r in rows] == ["send-day-2", "probe-seao"]


def test_empty_queue_is_silent_not_busy():
    _, q, j = sandbox(n=2)
    heartbeat.tick(q, j)
    heartbeat.tick(q, j)
    out = heartbeat.tick(q, j)
    assert out == {"skipped": "queue empty"}, out
    rows, _ = heartbeat.read_journal(j)
    assert len(rows) == 2, "an empty queue must not write rows"


def test_crash_before_journal_repeats_the_unit_but_never_skips_it():
    """The honest failure mode: at-least-once, not exactly-once."""
    d, q, j = sandbox()
    env = dict(os.environ, STOP_AFTER_ACTION="1")
    r = subprocess.run([sys.executable, os.path.join(HERE, "heartbeat.py"),
                        "--queue", q, "--journal", j],
                       env=env, capture_output=True, text=True)
    assert "crashed" in r.stdout, r.stdout + r.stderr
    assert not os.path.exists(j) or os.path.getsize(j) == 0, "no row may be written"
    # Next tick re-runs the same unit -> duplicate delivery, which the ACTION must absorb
    out = heartbeat.tick(q, j)
    assert out == {"ran": "send-day-2"}, out


def test_torn_tail_is_ignored_and_lock_respected():
    d, q, j = sandbox()
    with open(j, "w") as fh:
        fh.write(json.dumps({"key": "send-day-2", "result": "ok"}) + "\n")
        fh.write('{"key": "probe-seao", "resu')        # torn write from a crash
    rows, done = heartbeat.read_journal(j)
    assert done == {"send-day-2"} and len(rows) == 1, (rows, done)
    lock = open(j + ".lock", "a+")
    import fcntl
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    out = heartbeat.tick(q, j)
    lock.close()
    assert out == {"skipped": "another tick holds the lock"}, out


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    failed = 0
    for t in tests:
        try:
            t()
            print(f"PASS {t.__name__}")
        except AssertionError as e:
            failed += 1
            print(f"FAIL {t.__name__}: {e}")
    print(f"\n{len(tests) - failed} passed, {failed} failed")
    sys.exit(1 if failed else 0)
