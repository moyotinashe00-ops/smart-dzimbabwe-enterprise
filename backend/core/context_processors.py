from django.conf import settings


def platform(request):
    user = getattr(request, "user", None)
    operator = None
    if user is not None and user.is_authenticated:
        operator = getattr(user, "operator_profile", None)
    from core.models import PlatformSettings
    try:
        ps = PlatformSettings.load()
    except Exception:
        ps = None
    return {
        "platform": ps,
        "current_operator": operator,
        "is_platform_admin": bool(user and user.is_authenticated and user.is_superuser),
        "SITE_URL": getattr(settings, "SITE_URL", ""),
    }
