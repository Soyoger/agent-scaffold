"""步骤、token、费用和截止时间护栏的边界测试。"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from core.errors import GuardTripped
from core.types import Usage
from safety.guards import Guards


def test_guard_stops_at_max_steps() -> None:
    guards = Guards(max_steps=2)
    guards.check_step(1, Usage())
    with pytest.raises(GuardTripped):
        guards.check_step(2, Usage())


def test_guard_stops_expired_deadline() -> None:
    guards = Guards()
    with pytest.raises(GuardTripped):
        guards.check_deadline(datetime.now(UTC) - timedelta(seconds=1))


def test_guard_stops_cost_budget() -> None:
    guards = Guards(max_cost=0.1)
    with pytest.raises(GuardTripped):
        guards.check_budget(Usage(cost=0.2))
