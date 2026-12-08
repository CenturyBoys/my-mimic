import asyncio
import threading
import time
from datetime import datetime, timedelta, timezone

import pytest
from freezegun import freeze_time

import mr
from mr import Config, Mime
from mr.mime import _build_key, singleton_container
from mr.states.implementations.memory import MemoryState
from tests.config.test_config import StubState


def test_mime_singleton():
    a1 = Mime(1)
    a2 = Mime(2)
    assert id(a1) != id(a2)


@pytest.fixture()
def mime_default() -> type[Mime]:
    singleton_container.clean_references()
    Mime.set_config(config=Config(state=MemoryState))
    return Mime


def test_set_config(mime_default):
    assert issubclass(Mime._config.state, MemoryState)
    new_config = Config(state=StubState)
    mime_default.set_config(config=new_config)
    assert issubclass(Mime._config.state, StubState)


def teste_class_error():
    with pytest.raises(TypeError) as exception:

        @mr.Mime()
        class A:
            pass

    assert exception.value.args == (
        "Mr. Mime don`t support class memoization for this use meeseeks-singleton package\n"
        "link: https://pypi.org/project/meeseeks-singleton/",
    )


def test_sync_mimic_get_cached_return(mime_default):
    @mime_default(ttl=1)
    def cached_callback(param_a: int):
        return datetime.now(timezone.utc).timestamp()

    return_a1 = cached_callback(0)
    return_a2 = cached_callback(0)
    assert return_a1 == return_a2


def test_sync_mimic_get_renew_return(mime_default):
    @mime_default(ttl=1)
    def cached_callback(param_a: int):
        return datetime.now(timezone.utc).timestamp()

    datetime_now = datetime.now(timezone.utc)
    with freeze_time(datetime_now):
        return_a1 = cached_callback(0)
    datetime_now += timedelta(seconds=2)
    with freeze_time(datetime_now):
        return_a2 = cached_callback(0)
    assert return_a1 != return_a2


@pytest.mark.asyncio
async def test_async_mimic_get_cached_return(mime_default):
    @mime_default(ttl=1)
    async def cached_callback(param_a: int):
        return datetime.now(timezone.utc).timestamp()

    return_a1 = await cached_callback(0)
    return_a2 = await cached_callback(0)
    assert return_a1 == return_a2


@pytest.mark.asyncio
async def test_async_mimic_get_renew_return(mime_default):
    @mime_default(ttl=1)
    async def cached_callback(param_a: int):
        return datetime.now(timezone.utc).timestamp()

    datetime_now = datetime.now(timezone.utc)
    with freeze_time(datetime_now):
        return_a1 = await cached_callback(0)
    datetime_now += timedelta(seconds=2)
    with freeze_time(datetime_now):
        return_a2 = await cached_callback(0)
    assert return_a1 != return_a2


def test_sync_mimic_invalidate(mime_default):
    @mime_default(ttl=1)
    def cached_callback(param_a: int):
        return datetime.now(timezone.utc).timestamp()

    datetime_now = datetime.now(timezone.utc)
    with freeze_time(datetime_now):
        return_a1 = cached_callback(0)
        assert cached_callback(0) == return_a1
        cached_callback.invalidate(0)
    datetime_now += timedelta(seconds=2)
    with freeze_time(datetime_now):
        assert cached_callback(0) != return_a1


@pytest.mark.asyncio
async def test_async_mimic_invalidate(mime_default):
    @mime_default(ttl=1)
    async def cached_callback(param_a: int):
        return datetime.now(timezone.utc).timestamp()

    datetime_now = datetime.now(timezone.utc)
    with freeze_time(datetime_now):
        return_a1 = await cached_callback(0)
        assert await cached_callback(0) == return_a1
        await cached_callback.invalidate(0)
    datetime_now += timedelta(seconds=2)
    with freeze_time(datetime_now):
        assert await cached_callback(0) != return_a1


def test_build_key_distinguishes_kwarg_names():
    assert _build_key("", "f", (), {"x": 1}) != _build_key("", "f", (), {"y": 1})


def test_build_key_distinguishes_positional_boundaries():
    assert _build_key("", "f", (1, 23), {}) != _build_key("", "f", (12, 3), {})


def test_build_key_namespace_prefix():
    key = _build_key("tenant_a", "f", (1,), {})
    assert key.startswith("tenant_a:")
    assert key != _build_key("", "f", (1,), {})


def test_distinct_kwargs_do_not_collide(mime_default):
    calls = []

    @mime_default()
    def f(**kw):
        calls.append(kw)
        return dict(kw)

    assert f(x=1) == {"x": 1}
    assert f(y=1) == {"y": 1}
    assert len(calls) == 2


def test_falsy_return_is_cached(mime_default):
    calls = []

    @mime_default()
    def zero():
        calls.append(1)
        return 0

    assert zero() == 0
    assert zero() == 0
    assert len(calls) == 1


def test_sync_single_flight_disabled(mime_default):
    calls = []

    @mime_default(single_flight=False)
    def f(x):
        calls.append(x)
        return x

    assert f(5) == 5
    assert f(5) == 5
    assert len(calls) == 1


def test_single_flight_collapses_concurrent_sync_misses(mime_default):
    calls = []
    results = []

    @mime_default()
    def slow(x):
        calls.append(x)
        time.sleep(0.05)
        return x * 2

    threads = [
        threading.Thread(target=lambda: results.append(slow(3))) for _ in range(10)
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert results == [6] * 10
    assert len(calls) == 1


@pytest.mark.asyncio
async def test_single_flight_collapses_concurrent_async_misses(mime_default):
    calls = []

    @mime_default()
    async def slow(x):
        calls.append(x)
        await asyncio.sleep(0.05)
        return x * 2

    results = await asyncio.gather(*[slow(2) for _ in range(10)])
    assert results == [4] * 10
    assert len(calls) == 1


@pytest.mark.asyncio
async def test_async_single_flight_disabled(mime_default):
    calls = []

    @mime_default(single_flight=False)
    async def f(x):
        calls.append(x)
        return x

    assert await f(1) == 1
    assert await f(1) == 1
    assert len(calls) == 1


def test_batch_rejects_class(mime_default):
    with pytest.raises(TypeError):

        @mime_default().batch
        class A:
            pass


def test_batch_sync_caches_per_id(mime_default):
    calls = []

    @mime_default(ttl=60).batch
    def find_by_ids(ids):
        calls.append(list(ids))
        return {i: i * 10 for i in ids}

    assert find_by_ids([1, 2, 3]) == {1: 10, 2: 20, 3: 30}
    assert find_by_ids([2, 3, 4]) == {2: 20, 3: 30, 4: 40}
    # the second call only recomputed the one missing id
    assert calls == [[1, 2, 3], [4]]


def test_batch_does_not_cache_omitted_ids(mime_default):
    calls = []

    @mime_default().batch
    def f(ids):
        calls.append(list(ids))
        return {i: i for i in ids if i != 2}  # id 2 is never returned

    assert f([1, 2]) == {1: 1}
    assert f([1, 2]) == {1: 1}
    assert calls == [[1, 2], [2]]  # id 1 cached, id 2 recomputed


@pytest.mark.asyncio
async def test_batch_async_caches_per_id(mime_default):
    calls = []

    @mime_default(ttl=60).batch
    async def find_by_ids(ids):
        calls.append(list(ids))
        return {i: i * 10 for i in ids}

    assert await find_by_ids([1, 2]) == {1: 10, 2: 20}
    assert await find_by_ids([2, 3]) == {2: 20, 3: 30}
    assert calls == [[1, 2], [3]]
