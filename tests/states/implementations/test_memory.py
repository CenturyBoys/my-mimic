from random import randint

import pytest
from freezegun import freeze_time

from mr.states import MemoryState
from mr.states.interface import MISS, NO_TTL


def test_sync_set():
    state = MemoryState()
    with freeze_time("2023-01-14 12:00:01"):
        state.sync_set(1, 10, 1)
    assert state._state == {1: {"created_at": 1673697601.0, "ttl": 1, "value": 10}}


@pytest.mark.asyncio
async def test_async_set():
    state = MemoryState()
    with freeze_time("2023-01-14 12:00:01"):
        await state.async_set(1, 10)
    assert state._state == {1: {"created_at": 1673697601.0, "ttl": NO_TTL, "value": 10}}


@pytest.fixture()
def state_with_data():
    state = MemoryState()
    with freeze_time("2023-01-14 12:00:00"):
        data = [1, randint(1, 10), randint(1, 10)]
        state.sync_set(*data)
    return state, data


def test_sync_get_without_data(state_with_data):
    state, data = state_with_data
    value = state.sync_get(key=1)
    assert value is MISS


def test_sync_get_expired_ttl():
    state = MemoryState()
    with freeze_time("2023-01-14 12:00:00"):
        data = [1, randint(1, 10), 1]
        state.sync_set(*data)
    with freeze_time("2023-01-14 12:00:01"):
        value = state.sync_get(key=1)
    assert value == data[1]


def test_sync_get(state_with_data):
    state, data = state_with_data
    with freeze_time("2023-01-14 12:00:00"):
        value = state.sync_get(data[0])
    assert value == data[1]


def test_sync_get_without_ttl_set(state_with_data):
    state = MemoryState()
    data = [1, randint(1, 10)]
    state.sync_set(*data)
    value = state.sync_get(data[0])
    assert value == data[1]


@pytest.mark.asyncio
async def test_async_get_without_data(state_with_data):
    state, data = state_with_data
    value = await state.async_get(1)
    assert value is MISS


@pytest.mark.asyncio
async def test_async_get_expired_ttl(state_with_data):
    state, data = state_with_data
    with freeze_time("2023-01-14 13:00:00"):
        value = await state.async_get(1)
    assert value is MISS


@pytest.mark.asyncio
async def test_async_get(state_with_data):
    state, data = state_with_data
    with freeze_time("2023-01-14 12:00:00"):
        value = await state.async_get(data[0])
    assert value == data[1]


@pytest.mark.asyncio
async def test_async_get_without_ttl_set(state_with_data):
    state = MemoryState()
    data = [1, randint(1, 10)]
    await state.async_set(*data)
    value = await state.async_get(data[0])
    assert value == data[1]


def test_sync_unset_with_data():
    state = MemoryState()
    with freeze_time("2023-01-14 12:00:01"):
        state.sync_set(1, 10, 1)
    assert state._state == {1: {"created_at": 1673697601.0, "ttl": 1, "value": 10}}
    state.sync_unset(1)
    assert state._state == {}


def test_sync_unset_without_data():
    state = MemoryState()
    assert state._state == {}
    state.sync_unset(1)
    assert state._state == {}


@pytest.mark.asyncio
async def test_async_unset_with_data():
    state = MemoryState()
    with freeze_time("2023-01-14 12:00:01"):
        await state.async_set(1, 10, 1)
    assert state._state == {1: {"created_at": 1673697601.0, "ttl": 1, "value": 10}}
    await state.async_unset(1)
    assert state._state == {}


@pytest.mark.asyncio
async def test_async_unset_without_data():
    state = MemoryState()
    assert state._state == {}
    await state.async_unset(1)
    assert state._state == {}


@pytest.mark.parametrize("falsy", [0, "", [], {}, False, None])
def test_sync_get_caches_falsy_values(falsy):
    state = MemoryState()
    state.sync_set("k", falsy)
    assert state.sync_get("k") == falsy
    assert state.sync_get("k") is not MISS


def test_expired_entry_is_purged_on_get():
    state = MemoryState()
    with freeze_time("2023-01-14 12:00:00"):
        state.sync_set("k", 10, 1)
    with freeze_time("2023-01-14 12:00:05"):
        assert state.sync_get("k") is MISS
    assert "k" not in state._state


def test_sync_get_many_set_many():
    state = MemoryState()
    state.sync_set_many({"a": 1, "b": 2}, NO_TTL)
    assert state.sync_get_many(["a", "b", "c"]) == {"a": 1, "b": 2}


@pytest.mark.asyncio
async def test_async_get_many_set_many():
    state = MemoryState()
    await state.async_set_many({"a": 1, "b": 2}, NO_TTL)
    assert await state.async_get_many(["a", "b", "c"]) == {"a": 1, "b": 2}


def test_maxsize_evicts_least_recently_used():
    state = MemoryState(maxsize=2)
    state.sync_set("a", 1)
    state.sync_set("b", 2)
    state.sync_get("a")  # touch "a" so "b" becomes the LRU
    state.sync_set("c", 3)  # evicts "b"
    assert state.sync_get("a") == 1
    assert state.sync_get("b") is MISS
    assert state.sync_get("c") == 3
    assert len(state._state) == 2
