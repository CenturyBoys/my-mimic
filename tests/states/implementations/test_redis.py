import pickle
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from redis.asyncio.client import Redis as AsyncRedis
from redis.client import Redis as SyncRedis

from mr.states import RedisState
from mr.states.interface import MISS


def test_missing_config():
    with pytest.raises(KeyError) as exception:
        RedisState()
    assert exception.value.args[0] == "The config value REDIS_URL was not informed"


def test_sync_state():
    state = RedisState(REDIS_URL="redis://")
    with patch.object(SyncRedis, "from_url", side_effect=[MagicMock(), MagicMock()]):
        with state._sync_state() as a1:
            with state._sync_state() as a2:
                assert id(a1) == id(a2)


@pytest.mark.asyncio
async def test_async_state():
    state = RedisState(REDIS_URL="redis://")
    with patch.object(AsyncRedis, "from_url", side_effect=[AsyncMock(), AsyncMock()]):
        async with state._async_state() as a1:
            async with state._async_state() as a2:
                assert id(a1) == id(a2)


def test_sync_state_set():
    state = RedisState(REDIS_URL="redis://")
    mock_object = MagicMock()
    with patch.object(SyncRedis, "from_url", return_value=mock_object):
        state.sync_set(1, 10, 1)
        state.sync_set(1, 10, 1)
    assert mock_object.set.call_count == 2
    assert mock_object.set.call_args.kwargs == {"ex": 1}


@pytest.mark.asyncio
async def test_async_state_set():
    state = RedisState(REDIS_URL="redis://")
    mock_object = AsyncMock()
    with patch.object(AsyncRedis, "from_url", return_value=mock_object):
        await state.async_set(1, 10, 1)
        await state.async_set(1, 10, 1)
    assert mock_object.set.call_count == 2
    assert mock_object.set.call_args.kwargs == {"ex": 1}


def test_sync_set():
    state = RedisState(REDIS_URL="redis://")
    mock_object = MagicMock()
    with patch.object(SyncRedis, "from_url", return_value=mock_object):
        state.sync_set(1, 10, 1)
    mock_object.set.assert_called_once()


@pytest.mark.asyncio
async def test_async_set():
    state = RedisState(REDIS_URL="redis://")
    mock_object = AsyncMock()
    with patch.object(AsyncRedis, "from_url", return_value=mock_object):
        await state.async_set(1, 10, 1)
    mock_object.set.assert_called_once()


def test_sync_get_none():
    state = RedisState(REDIS_URL="redis://")
    mock_object = MagicMock()
    mock_object.get.return_value = None
    with patch.object(SyncRedis, "from_url", return_value=mock_object):
        value = state.sync_get(1)
    assert value is MISS
    mock_object.get.assert_called_once()


@pytest.mark.asyncio
async def test_async_get_none():
    state = RedisState(REDIS_URL="redis://")
    mock_object = AsyncMock()
    mock_object.get.return_value = None
    with patch.object(AsyncRedis, "from_url", return_value=mock_object):
        value = await state.async_get(1)
    assert value is MISS
    mock_object.get.assert_called_once()


def test_sync_get():
    state = RedisState(REDIS_URL="redis://")
    mock_object = MagicMock()
    mock_object.get.return_value = pickle.dumps(1)
    with patch.object(SyncRedis, "from_url", return_value=mock_object):
        value = state.sync_get(1)
    assert value == 1
    mock_object.get.assert_called_once()


@pytest.mark.asyncio
async def test_async_get():
    state = RedisState(REDIS_URL="redis://")
    mock_object = AsyncMock()
    mock_object.get.return_value = pickle.dumps(1)
    with patch.object(AsyncRedis, "from_url", return_value=mock_object):
        value = await state.async_get(1)
    assert value == 1
    mock_object.get.assert_called_once()


def test_sync_get_cached_none_is_not_miss():
    state = RedisState(REDIS_URL="redis://")
    mock_object = MagicMock()
    mock_object.get.return_value = pickle.dumps(None)
    with patch.object(SyncRedis, "from_url", return_value=mock_object):
        value = state.sync_get(1)
    assert value is None
    assert value is not MISS


def test_sync_get_many_uses_mget():
    state = RedisState(REDIS_URL="redis://")
    mock_object = MagicMock()
    mock_object.mget.return_value = [pickle.dumps(1), None]
    with patch.object(SyncRedis, "from_url", return_value=mock_object):
        out = state.sync_get_many(["k1", "k2"])
    mock_object.mget.assert_called_once_with(["k1", "k2"])
    assert out == {"k1": 1}


def test_sync_set_many_uses_pipeline():
    state = RedisState(REDIS_URL="redis://")
    mock_object = MagicMock()
    pipe = MagicMock()
    mock_object.pipeline.return_value = pipe
    with patch.object(SyncRedis, "from_url", return_value=mock_object):
        state.sync_set_many({"k1": 1, "k2": 2}, 5)
    assert pipe.set.call_count == 2
    pipe.execute.assert_called_once()


def test_get_many_set_many_empty_are_noops():
    state = RedisState(REDIS_URL="redis://")
    assert state.sync_get_many([]) == {}
    state.sync_set_many({}, 5)


@pytest.mark.asyncio
async def test_async_get_many_set_many_empty_are_noops():
    state = RedisState(REDIS_URL="redis://")
    assert await state.async_get_many([]) == {}
    await state.async_set_many({}, 5)


@pytest.mark.asyncio
async def test_async_get_many_uses_mget():
    state = RedisState(REDIS_URL="redis://")
    mock_object = AsyncMock()
    mock_object.mget.return_value = [pickle.dumps(1), None]
    with patch.object(AsyncRedis, "from_url", return_value=mock_object):
        out = await state.async_get_many(["k1", "k2"])
    assert out == {"k1": 1}


@pytest.mark.asyncio
async def test_async_set_many_uses_pipeline():
    state = RedisState(REDIS_URL="redis://")
    mock_object = AsyncMock()
    pipe = MagicMock()
    pipe.execute = AsyncMock()
    mock_object.pipeline = MagicMock(return_value=pipe)
    with patch.object(AsyncRedis, "from_url", return_value=mock_object):
        await state.async_set_many({"k1": 1, "k2": 2}, 5)
    assert pipe.set.call_count == 2
    pipe.execute.assert_awaited_once()


def test_sync_state_unset():
    state = RedisState(REDIS_URL="redis://")
    mock_object = MagicMock()
    with patch.object(SyncRedis, "from_url", return_value=mock_object):
        state.sync_unset(1)
    assert mock_object.delete.call_count == 1


@pytest.mark.asyncio
async def test_async_state_unset():
    state = RedisState(REDIS_URL="redis://")
    mock_object = AsyncMock()
    with patch.object(AsyncRedis, "from_url", return_value=mock_object):
        await state.async_unset(1)
    assert mock_object.delete.call_count == 1
