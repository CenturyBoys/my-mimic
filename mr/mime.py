"""
Mr Mime is a function decorator for cache/memoization
"""

import asyncio
import functools
import hashlib
import inspect
import threading
from collections.abc import Callable
from typing import Any, TypeVar, cast
from weakref import WeakValueDictionary

import meeseeks

from mr.config import Config
from mr.states.implementations.memory import MemoryState
from mr.states.interface import MISS, NO_TTL, Ttl

T = TypeVar("T", bound=Callable[..., Any])
_C = TypeVar("_C")
_L = TypeVar("_L")

singleton_container = cast(Callable[[_C], _C], meeseeks.OnlyOne(by_args_hash=True))


class _SyncLock:
    """A threading lock that is weak-referenceable on every supported Python.

    ``_thread.lock`` only gained weakref support in recent CPython, so it can't
    live in a ``WeakValueDictionary`` directly across 3.10+.
    """

    __slots__ = ("_lock", "__weakref__")

    def __init__(self) -> None:
        self._lock = threading.Lock()

    def __enter__(self) -> "_SyncLock":
        self._lock.acquire()
        return self

    def __exit__(self, *_: Any) -> None:
        self._lock.release()


def _build_key(
    namespace: str, func_name: str, args: tuple[Any, ...], kwargs: dict[str, Any]
) -> str:
    """
    Build a collision-safe cache key.

    Unlike a bare ``str()`` concatenation this keeps the kwargs *names* (so
    ``f(x=1)`` and ``f(y=1)`` differ), keeps positional/keyword boundaries and
    element separators (so ``f(1, 23)`` and ``f(12, 3)`` differ), and hashes
    with the cheaper, non-cryptographic blake2b.
    """
    payload = repr((func_name, args, tuple(sorted(kwargs.items()))))
    digest = hashlib.blake2b(payload.encode(), digest_size=16).hexdigest()
    prefix = f"{namespace}:" if namespace else ""
    return f"{prefix}{func_name}:{digest}"


def _get_lock(
    registry: "WeakValueDictionary[str, _L]",
    guard: threading.Lock,
    key: str,
    factory: Callable[[], _L],
) -> _L:
    """Fetch (or lazily create) the per-key lock used for single-flight."""
    lock = registry.get(key)
    if lock is None:
        with guard:
            lock = registry.get(key)
            if lock is None:
                lock = factory()
                registry[key] = lock
    return lock


@singleton_container
class Mime:
    """
    Decorator to aplay cache/memoization on your functions
    """

    _config: Config = Config(state=MemoryState)

    @classmethod
    def set_config(cls, config: Config) -> None:
        """
        Replace the default config

        :param config: Config. IS an instance os Config class
        :return: None
        """
        cls._config = config

    def __init__(self, ttl: Ttl = NO_TTL, single_flight: bool = True) -> None:
        """
        :param ttl: seconds the entry lives, or ``NO_TTL`` to never expire.
        :param single_flight: when True, concurrent misses of the same key
            compute the wrapped function once instead of stampeding it.
        """
        self._ttl = ttl
        self._single_flight = single_flight

    def __call__(self, callable_obj: T) -> T:
        if inspect.isclass(callable_obj):
            raise TypeError(
                "Mr. Mime don`t support class memoization for this use meeseeks-singleton package\n"
                "link: https://pypi.org/project/meeseeks-singleton/"
            )
        func_name = getattr(callable_obj, "__name__", "")
        locks_guard = threading.Lock()

        if inspect.iscoroutinefunction(callable_obj):
            async_locks: WeakValueDictionary[str, asyncio.Lock] = WeakValueDictionary()

            @functools.wraps(callable_obj)
            async def async_mimic(*args: Any, **kwargs: Any) -> Any:
                key = _build_key(self._config.namespace, func_name, args, kwargs)
                state = self._config.initialized_state
                cached = await state.async_get(key=key)
                if cached is not MISS:
                    return cached
                if not self._single_flight:
                    value = await callable_obj(*args, **kwargs)
                    await state.async_set(key=key, value=value, ttl=self._ttl)
                    return value
                lock = _get_lock(async_locks, locks_guard, key, asyncio.Lock)
                async with lock:
                    cached = await state.async_get(key=key)
                    if cached is not MISS:
                        return cached
                    value = await callable_obj(*args, **kwargs)
                    await state.async_set(key=key, value=value, ttl=self._ttl)
                    return value

            async def async_invalidate(*args: Any, **kwargs: Any) -> None:
                """Drop the cached entry for ``callable_obj(*args, **kwargs)``."""
                key = _build_key(self._config.namespace, func_name, args, kwargs)
                state = self._config.initialized_state
                await state.async_unset(key=key)

            async_mimic.invalidate = async_invalidate  # type: ignore[attr-defined]
            return cast(T, async_mimic)

        sync_locks: WeakValueDictionary[str, _SyncLock] = WeakValueDictionary()

        @functools.wraps(callable_obj)
        def sync_mimic(*args: Any, **kwargs: Any) -> Any:
            key = _build_key(self._config.namespace, func_name, args, kwargs)
            state = self._config.initialized_state
            cached = state.sync_get(key=key)
            if cached is not MISS:
                return cached
            if not self._single_flight:
                value = callable_obj(*args, **kwargs)
                state.sync_set(key=key, value=value, ttl=self._ttl)
                return value
            lock = _get_lock(sync_locks, locks_guard, key, _SyncLock)
            with lock:
                cached = state.sync_get(key=key)
                if cached is not MISS:
                    return cached
                value = callable_obj(*args, **kwargs)
                state.sync_set(key=key, value=value, ttl=self._ttl)
                return value

        def invalidate(*args: Any, **kwargs: Any) -> None:
            """Drop the cached entry for ``callable_obj(*args, **kwargs)``."""
            key = _build_key(self._config.namespace, func_name, args, kwargs)
            state = self._config.initialized_state
            state.sync_unset(key=key)

        sync_mimic.invalidate = invalidate  # type: ignore[attr-defined]
        return cast(T, sync_mimic)

    def batch(self, callable_obj: Callable[..., Any]) -> Callable[..., Any]:
        """
        Per-item memoization for "fetch many" functions.

        The decorated function takes an iterable of ids as its first argument
        (plus optional ``*args``/``**kwargs`` shared by the batch) and returns a
        ``{id: value}`` mapping. Each id is cached under its own key, so a call
        only invokes the wrapped function for the ids that are *not* cached, and
        backends that support it (Redis) read/write the batch in one round-trip
        via ``MGET``/pipeline. Ids omitted from the returned mapping are not
        cached (no negative caching). Single-flight does not apply to batches.
        """
        if inspect.isclass(callable_obj):
            raise TypeError(
                "Mr. Mime don`t support class memoization for this use meeseeks-singleton package\n"
                "link: https://pypi.org/project/meeseeks-singleton/"
            )
        func_name = getattr(callable_obj, "__name__", "")

        def _keymap(
            ids: list[Any], args: tuple[Any, ...], kwargs: dict[str, Any]
        ) -> dict[Any, str]:
            namespace = self._config.namespace
            return {
                item: _build_key(namespace, func_name, (item, *args), kwargs)
                for item in ids
            }

        if inspect.iscoroutinefunction(callable_obj):

            @functools.wraps(callable_obj)
            async def async_batch(
                ids: Any, *args: Any, **kwargs: Any
            ) -> dict[Any, Any]:
                ids = list(ids)
                keymap = _keymap(ids, args, kwargs)
                state = self._config.initialized_state
                found = await state.async_get_many(list(keymap.values()))
                result: dict[Any, Any] = {}
                missing = []
                for item in ids:
                    key = keymap[item]
                    if key in found:
                        result[item] = found[key]
                    else:
                        missing.append(item)
                if missing:
                    computed = await callable_obj(missing, *args, **kwargs)
                    await state.async_set_many(
                        {keymap[item]: value for item, value in computed.items()},
                        self._ttl,
                    )
                    result.update(computed)
                return result

            return async_batch

        @functools.wraps(callable_obj)
        def sync_batch(ids: Any, *args: Any, **kwargs: Any) -> dict[Any, Any]:
            ids = list(ids)
            keymap = _keymap(ids, args, kwargs)
            state = self._config.initialized_state
            found = state.sync_get_many(list(keymap.values()))
            result: dict[Any, Any] = {}
            missing = []
            for item in ids:
                key = keymap[item]
                if key in found:
                    result[item] = found[key]
                else:
                    missing.append(item)
            if missing:
                computed = callable_obj(missing, *args, **kwargs)
                state.sync_set_many(
                    {keymap[item]: value for item, value in computed.items()},
                    self._ttl,
                )
                result.update(computed)
            return result

        return sync_batch
