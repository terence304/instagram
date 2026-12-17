"""Tests for Snowflake ID generator."""

import sys
import os
import threading

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from services.id_generator import SnowflakeIDGenerator


def test_generates_unique_ids():
    gen = SnowflakeIDGenerator()
    ids = [gen.generate() for _ in range(1000)]
    assert len(set(ids)) == 1000


def test_ids_are_monotonically_increasing():
    gen = SnowflakeIDGenerator()
    ids = [gen.generate() for _ in range(100)]
    assert ids == sorted(ids)


def test_thread_safety():
    gen = SnowflakeIDGenerator()
    results = []
    lock = threading.Lock()

    def worker():
        batch = [gen.generate() for _ in range(500)]
        with lock:
            results.extend(batch)

    threads = [threading.Thread(target=worker) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert len(results) == 2000
    assert len(set(results)) == 2000


def test_extract_timestamp():
    gen = SnowflakeIDGenerator()
    sid = gen.generate()
    ts = SnowflakeIDGenerator.extract_timestamp(sid)
    import time
    now = int(time.time() * 1000)
    assert abs(now - ts) < 1000  # within 1 second


def test_invalid_ids():
    import pytest
    with pytest.raises(ValueError):
        SnowflakeIDGenerator(datacenter_id=32)
    with pytest.raises(ValueError):
        SnowflakeIDGenerator(machine_id=-1)
