import os
import tempfile
from pathlib import Path
from random import randint
from tempfile import TemporaryDirectory

import pytest
from freezegun import freeze_time

from mr.states import TempFileState
from mr.states.interface import MISS, NO_TTL


def test_wrong_config():
    with pytest.raises(TypeError) as exception:
        TempFileState(BASE_PATH=10)
    assert exception.value.args[0] == "The config value BASE_PATH is not a valid Path"


def test_default():
    state = TempFileState()
    assert isinstance(state._temp_folder, TemporaryDirectory)
    assert str(state._path) == str(Path(state._temp_folder.name))


def test_static_without_base_path():
    state = TempFileState(STATIC=True)
    assert str(state._path) == str(Path(tempfile.gettempdir()))


def test_static_with_base_path():
    state = TempFileState(STATIC=False, BASE_PATH=os.getcwd())
    assert isinstance(state._temp_folder, TemporaryDirectory)
    assert str(state._path) == str(Path(state._temp_folder.name))
    assert str(Path(state._temp_folder.name)).endswith(state._temp_folder.name)


def test_sync_set_roundtrip():
    state = TempFileState()
    with freeze_time("2023-01-14 12:00:01"):
        state.sync_set(1, 10, 1)
        assert state.sync_get(1) == 10


@pytest.mark.asyncio
async def test_async_set_roundtrip():
    state = TempFileState()
    with freeze_time("2023-01-14 12:00:01"):
        await state.async_set(1, 10, 1)
        assert await state.async_get(1) == 10


@pytest.fixture()
def state_with_data():
    state = TempFileState()
    with freeze_time("2023-01-14 12:00:00"):
        data = [1, randint(1, 10), randint(1, 10)]
        state.sync_set(*data)
    return state, data


def test_sync_get_without_data(state_with_data):
    state, data = state_with_data
    value = state.sync_get(1)
    assert value is MISS


def test_sync_get_expired_ttl():
    state = TempFileState()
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


def test_sync_get_without_set():
    state = TempFileState()
    value = state.sync_get(1)
    assert value is MISS


@pytest.mark.asyncio
async def test_async_get_without_set():
    state = TempFileState()
    value = await state.async_get(1)
    assert value is MISS


def test_sync_get_without_ttl_set(state_with_data):
    state = TempFileState()
    data = [1, randint(1, 10), NO_TTL]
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
    state = TempFileState()
    data = [1, randint(1, 10), NO_TTL]
    await state.async_set(*data)
    value = await state.async_get(data[0])
    assert value == data[1]


@pytest.mark.parametrize("falsy", [0, "", [], {}, False, None])
def test_sync_get_caches_falsy_values(falsy):
    state = TempFileState()
    state.sync_set("falsy", falsy)
    assert state.sync_get("falsy") == falsy
    assert state.sync_get("falsy") is not MISS


def test_expired_file_is_removed_on_get():
    state = TempFileState()
    with freeze_time("2023-01-14 12:00:00"):
        state.sync_set("k", 10, 1)
    path = state.get_path("k")
    assert path.exists()
    with freeze_time("2023-01-14 12:00:05"):
        assert state.sync_get("k") is MISS
    assert not path.exists()


def test_sync_unset(state_with_data):
    state, data = state_with_data
    _key = "key_1"
    state.sync_set(_key, 10, 1)
    assert state.sync_get(_key) == 10
    state.sync_unset(_key)
    assert state.sync_get(_key) is MISS


def test_sync_unset_without_set(state_with_data):
    state, data = state_with_data
    _key = "key_1"
    state.sync_unset(_key)
    assert state.sync_get(_key) is MISS


@pytest.mark.asyncio
async def test_async_unset(state_with_data):
    state, data = state_with_data
    _key = "key_1"
    await state.async_set(_key, 10, 1)
    assert await state.async_get(_key) == 10
    await state.async_unset(_key)
    assert await state.async_get(_key) is MISS


@pytest.mark.asyncio
async def test_async_unset_without_set(state_with_data):
    state, data = state_with_data
    _key = "key_1"
    await state.async_unset(_key)
    assert await state.async_get(_key) is MISS
