"""Cache helpers with version-based invalidation (tasks 21, 156, 159)."""
from django.core.cache import cache

VERSION_KEY = "ss:stats:version"


def stats_version():
    version = cache.get(VERSION_KEY)
    if version is None:
        cache.set(VERSION_KEY, 1, None)
        version = 1
    return version


def invalidate_stats():
    try:
        cache.incr(VERSION_KEY)
    except ValueError:
        cache.set(VERSION_KEY, 2, None)


def cached_stats(name, builder, timeout=300):
    key = f"ss:stats:{stats_version()}:{name}"
    value = cache.get(key)
    if value is None:
        value = builder()
        cache.set(key, value, timeout)
    return value
