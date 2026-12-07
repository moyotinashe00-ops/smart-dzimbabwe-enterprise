from django.conf import settings
from django.utils import translation


class CookieLanguageMiddleware:
    """
    English unless the visitor has picked another language with the switcher.
    (Django's LocaleMiddleware would also follow the browser's language header;
    the platform wants English as the default for everyone.)
    """

    def __init__(self, get_response):
        self.get_response = get_response
        self.supported = {code for code, _ in settings.LANGUAGES}

    def __call__(self, request):
        lang = request.COOKIES.get(settings.LANGUAGE_COOKIE_NAME) or settings.LANGUAGE_CODE
        if lang not in self.supported:
            lang = settings.LANGUAGE_CODE
        translation.activate(lang)
        request.LANGUAGE_CODE = lang
        response = self.get_response(request)
        response.headers.setdefault("Content-Language", lang)
        translation.deactivate()
        return response
