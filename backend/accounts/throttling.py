from django.conf import settings
from django.core.cache import cache


def _key(identifier, request):
    # Track failures per address and normalized identifier, not per session.
    ip = request.META.get('REMOTE_ADDR', 'unknown')
    return f'login-failures:{ip}:{identifier.strip().lower()}'


def failures(identifier, request):
    return cache.get(_key(identifier, request), 0)


def remaining(identifier, request):
    return max(settings.LOGIN_MAX_ATTEMPTS - failures(identifier, request), 0)


def is_locked(identifier, request):
    return failures(identifier, request) >= settings.LOGIN_MAX_ATTEMPTS


def record_failure(identifier, request):
    key = _key(identifier, request)
    count = cache.get(key, 0) + 1
    cache.set(key, count, timeout=settings.LOGIN_LOCKOUT_SECONDS)
    return max(settings.LOGIN_MAX_ATTEMPTS - count, 0)


def clear(identifier, request):
    cache.delete(_key(identifier, request))
