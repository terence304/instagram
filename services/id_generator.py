"""
Snowflake ID Generator

Generates globally unique, time-sortable 64-bit IDs without coordination.

Layout (64 bits total):
| 1 bit unused | 41 bits timestamp (ms) | 5 bits datacenter | 5 bits machine | 12 bits sequence |

- 41 bits timestamp -> ~69 years from epoch
- 5 bits datacenter -> 32 datacenters
- 5 bits machine -> 32 machines per datacenter
- 12 bits sequence -> 4096 IDs per millisecond per machine
"""

import threading
import time

# Custom epoch: 2024-01-01 00:00:00 UTC
EPOCH = 1704067200000

DATACENTER_BITS = 5
MACHINE_BITS = 5
SEQUENCE_BITS = 12

MAX_DATACENTER_ID = (1 << DATACENTER_BITS) - 1  # 31
MAX_MACHINE_ID = (1 << MACHINE_BITS) - 1  # 31
MAX_SEQUENCE = (1 << SEQUENCE_BITS) - 1  # 4095

MACHINE_SHIFT = SEQUENCE_BITS  # 12
DATACENTER_SHIFT = SEQUENCE_BITS + MACHINE_BITS  # 17
TIMESTAMP_SHIFT = SEQUENCE_BITS + MACHINE_BITS + DATACENTER_BITS  # 22


class SnowflakeIDGenerator:
    """Thread-safe Snowflake ID generator."""

    def __init__(self, datacenter_id: int = 0, machine_id: int = 0):
        if datacenter_id < 0 or datacenter_id > MAX_DATACENTER_ID:
            raise ValueError(f"datacenter_id must be 0-{MAX_DATACENTER_ID}")
        if machine_id < 0 or machine_id > MAX_MACHINE_ID:
            raise ValueError(f"machine_id must be 0-{MAX_MACHINE_ID}")

        self.datacenter_id = datacenter_id
        self.machine_id = machine_id
        self._sequence = 0
        self._last_timestamp = -1
        self._lock = threading.Lock()

    def _current_millis(self) -> int:
        return int(time.time() * 1000)

    def _wait_next_millis(self, last_ts: int) -> int:
        ts = self._current_millis()
        while ts <= last_ts:
            ts = self._current_millis()
        return ts

    def generate(self) -> int:
        """Generate a new unique Snowflake ID."""
        with self._lock:
            ts = self._current_millis()

            if ts < self._last_timestamp:
                raise RuntimeError(
                    f"Clock moved backwards by {self._last_timestamp - ts}ms"
                )

            if ts == self._last_timestamp:
                self._sequence = (self._sequence + 1) & MAX_SEQUENCE
                if self._sequence == 0:
                    ts = self._wait_next_millis(self._last_timestamp)
            else:
                self._sequence = 0

            self._last_timestamp = ts

            return (
                ((ts - EPOCH) << TIMESTAMP_SHIFT)
                | (self.datacenter_id << DATACENTER_SHIFT)
                | (self.machine_id << MACHINE_SHIFT)
                | self._sequence
            )

    @staticmethod
    def extract_timestamp(snowflake_id: int) -> int:
        """Extract the Unix timestamp (ms) from a Snowflake ID."""
        return (snowflake_id >> TIMESTAMP_SHIFT) + EPOCH
