from django.core.cache import cache


def client_ip(request):
    forwarded = request.META.get('HTTP_X_FORWARDED_FOR', '')
    if forwarded:
        return forwarded.split(',')[0].strip()
    return request.META.get('REMOTE_ADDR', 'unknown')


def rate_limit(request, scope, limit=10, window=60):
    key = f'ratelimit:{scope}:{client_ip(request)}'
    added = cache.add(key, 1, window)
    if added:
        return True, limit - 1
    count = cache.incr(key)
    return count <= limit, max(limit - count, 0)
