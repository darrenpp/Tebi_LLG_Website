from django.conf import settings


def production_settings(request):
    return {
        'GOOGLE_ANALYTICS_ID': getattr(settings, 'GOOGLE_ANALYTICS_ID', ''),
        'GOFUNDME_URL': getattr(settings, 'GOFUNDME_URL', ''),
        'SITE_NAME': 'Tebi Community Youth Development Foundation Inc',
        'SITE_SLOGAN': 'Empower Youth, Build Community, inspire',
    }
