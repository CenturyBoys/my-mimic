# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [1.0.0] - 2026-12-08

This is a breaking release focused on correctness, performance and feature parity with
mature cache libraries. **The cache key format changed**, so entries written by earlier
versions will never be read again — flush shared backends (Redis/temp) on upgrade, or
start them under a fresh `namespace`.

### Added
- `Mime(...).batch`: per-item memoization for "fetch many" functions — only the
  uncached ids are computed, and `RedisState` reads/writes the batch in one round-trip
  via `MGET`/pipeline. Backed by new `(sync|async)_(get|set)_many` methods on `IState`
  (concrete defaults, so existing custom backends keep working).
- `Config.namespace`: a prefix mixed into every cache key, for isolating tenants/apps
  that share a backend and for forcing a clean cutover on deploys that change the shape
  of cached values.
- `MemoryState(maxsize=...)`: optional LRU bound that evicts the least-recently-used
  entry once full; expired entries are now purged on read instead of lingering.
- `Mime(single_flight=True)` (default): collapses concurrent misses of the same key into
  a single computation, preventing cache stampede / thundering-herd.
- `MISS` sentinel on the state interface so falsy return values can be cached.

### Changed
- **Collision-safe cache keys.** Keys are now built from `repr((func_name, args, sorted
  kwargs))` hashed with `blake2b`, keeping keyword *names* and positional/separator
  boundaries. The old `str()`-concatenation + `sha256` approach could collide
  (`f(x=1)`/`f(y=1)`, `f(1, 23)`/`f(12, 3)`) and was `O(n)` in the argument size.
- `NO_TTL` is now a dedicated public sentinel type instead of `inspect._empty`.
- TTL bookkeeping uses `time.time()` instead of constructing `datetime` objects.
- `TempFileState` serializes the whole entry in a single pickle pass (was double-pickled)
  and opens files without a preceding `exists()` stat; expired files are deleted on read.
- The decorator reads the state directly on the hot path, dropping the per-call no-op
  context manager. `Mime.sync_acquire_state`/`async_acquire_state` and the equivalent
  `Config` methods were removed (use `Config.initialized_state`).

### Fixed
- Falsy return values (`0`, `""`, `[]`, `{}`, `False`, `None`) are cached correctly
  instead of being treated as a miss and recomputed on every call.
- `RedisState` no longer sets keys with `nx=True`, so writes refresh the value and
  `invalidate` + recompute works as expected.

### Security
- Documented that `RedisState`/`TempFileState` use `pickle`: never point them at a store
  writable by untrusted parties.

## [0.6.0] - 2026-10-21

### Added
- Public `invalidate(*args, **kwargs)` method on every decorated function (awaitable
  for async functions) that drops the cached entry for a specific call — the key is
  `sha256(func_name + args + kwargs)`, mirroring `functools.lru_cache.cache_clear`.
- `py.typed` marker (PEP 561) so downstream users get inline type information.
- `NO_TTL` sentinel and the `Ttl` type alias on the state interface, replacing the use
  of the private `inspect._empty`.
- CI/CD and project tooling:
  - GitHub Actions CI running ruff, strict mypy and pytest across Python 3.10–3.13.
  - PyPI publishing workflow via Trusted Publishing, skipping already-published versions.
  - Codecov integration (`codecov.yml`).
  - `CONTRIBUTING.md` and `CLAUDE.md`.

### Changed
- Migrated packaging from Poetry to **uv** (PEP 621 `pyproject.toml`, `hatchling` build
  backend, `[dependency-groups]`); added `uv.lock` and dropped `poetry.lock`.
- Enabled **strict mypy** type checking across `mr/` and fully annotated the package.
- Pre-commit hooks now run through uv (ruff, ruff-format, mypy, pytest, mutatest).
- `TempFileState` pins the pickle protocol to 4 for a stable on-disk format across
  Python versions.
- Replaced the deprecated `datetime.utcnow()` with timezone-aware
  `datetime.now(timezone.utc)`.

### Fixed
- Extras re-export appended `"RedisState"` / `"TempFileState"` to `__all__`
  character-by-character instead of the module name.
- `Mime.sync_acquire_state` used the async context manager inside a synchronous `with`.
- `RedisState` passed the "no TTL" sentinel as the Redis `ex` expiry; it now maps to
  `None` (never expires).

[Unreleased]: https://github.com/CenturyBoys/my-mimic/compare/v1.0.0...HEAD
[1.0.0]: https://github.com/CenturyBoys/my-mimic/compare/v0.6.0...v1.0.0
[0.6.0]: https://github.com/CenturyBoys/my-mimic/releases/tag/v0.6.0
