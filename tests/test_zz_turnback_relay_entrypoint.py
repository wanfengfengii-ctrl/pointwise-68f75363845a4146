"""Turnback relay scenarios wired into unittest discovery.

The assertions and fault fixtures live in ``examples.turnback_drill``; this
module only runs them on a fresh real-HTTP ``Desk`` so the standard regression
entry also exercises the two-gate relay.  The module name is intentionally
specific to avoid colliding with externally supplied test modules.
"""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from examples.turnback_drill import contested, east_first, fixture, west_first
from tests.support import Desk


class TurnbackDrillEntrypointTests(unittest.TestCase):
    def _run(self, scenario):
        with TemporaryDirectory() as directory, Desk(Path(directory)) as desk:
            scenario(desk)

    def test_fixture_fault_harness(self):
        self._run(fixture)

    def test_west_first_ordering(self):
        self._run(west_first)

    def test_east_first_offline_return(self):
        self._run(east_first)

    def test_contested_grant_vs_departure(self):
        self._run(contested)


if __name__ == '__main__':
    unittest.main()
