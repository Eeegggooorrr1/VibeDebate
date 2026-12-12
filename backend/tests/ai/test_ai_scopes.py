import asyncio
from uuid import uuid4

import pytest

from vibedebate.ai.retry.state import RetryState
from vibedebate.ai.usage.context import AIUsageContext


def test_retry_state_is_instance_owned_and_nested_scopes_restore_outer_state():
    first = RetryState()
    second = RetryState()

    with first.scope():
        first.request_repair(True)
        assert first.active and first.repair_requested
        assert not second.active and not second.repair_requested

        with first.scope():
            assert first.active and not first.repair_requested

        assert first.active and first.repair_requested

    assert not first.active and not first.repair_requested


@pytest.mark.asyncio
async def test_usage_scopes_are_isolated_between_parallel_tasks_and_instances():
    context = AIUsageContext()
    independent = AIUsageContext()
    owners = [uuid4(), uuid4()]
    gate = asyncio.Event()
    entered = 0

    async def operation(owner):
        nonlocal entered
        with context.scope(owner, "outer"):
            entered += 1
            if entered == 2:
                gate.set()
            await gate.wait()

            assert context.current.user_id == owner
            assert independent.current is None

            with context.scope(owner, "inner"):
                await asyncio.sleep(0)
                assert context.current.operation_type == "inner"

            assert context.current.operation_type == "outer"

        assert context.current is None

    await asyncio.gather(*(operation(owner) for owner in owners))
    assert context.current is None
