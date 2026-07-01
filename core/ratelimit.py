from django.conf import settings
from django.core.cache import cache


def client_ip(request):
    remote_addr = request.META.get('REMOTE_ADDR', 'unknown')
    trusted_proxies = set(getattr(settings, 'TRUSTED_PROXY_IPS', []))
    forwarded = request.META.get('HTTP_X_FORWARDED_FOR', '')
    if forwarded and remote_addr in trusted_proxies:
        return forwarded.split(',')[0].strip()
    real_ip = request.META.get('HTTP_X_REAL_IP', '')
    if real_ip and remote_addr in trusted_proxies:
        return real_ip.strip()
    return remote_addr


def rate_limit(request, scope, limit=10, window=60):
    key = f'ratelimit:{scope}:{client_ip(request)}'
    added = cache.add(key, 1, window)
    if added:
        return True, limit - 1
    count = cache.incr(key)
    return count <= limit, max(limit - count, 0)
