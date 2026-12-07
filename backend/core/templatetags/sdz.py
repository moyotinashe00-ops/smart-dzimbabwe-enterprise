from decimal import Decimal

from django import template
from django.utils.html import format_html
from django.utils.translation import gettext as _, gettext_lazy

register = template.Library()

SERVICE_ICONS = {
    "homestay": "bi-house-heart", "guide": "bi-signpost-split", "artisan": "bi-palette2",
    "experience": "bi-music-note-beamed", "other": "bi-stars",
}
SERVICE_SHORT = {"homestay": gettext_lazy("Homestay"), "guide": gettext_lazy("Guided"), "artisan": gettext_lazy("Craft"),
                 "experience": gettext_lazy("Experience"), "other": gettext_lazy("Experience")}
METHOD_LABELS = {"card": "Card", "bank": "Bank", "ecocash": "EcoCash", "onemoney": "OneMoney", "innbucks": "InnBucks"}


@register.filter
def money(value):
    try:
        v = Decimal(value or 0)
    except Exception:
        return value
    sign = "-" if v < 0 else ""
    return f"{sign}${abs(v):,.2f}"


@register.filter
def money0(value):
    try:
        v = Decimal(value or 0)
    except Exception:
        return value
    return f"${v:,.0f}" if v == v.to_integral() else f"${v:,.2f}"


@register.filter
def per_unit(storefront):
    return "night" if getattr(storefront, "service_type", "") == "homestay" else "person"


@register.filter
def service_icon(service_type):
    return SERVICE_ICONS.get(service_type, "bi-stars")


@register.filter
def service_short(service_type):
    return SERVICE_SHORT.get(service_type, "Experience")


@register.filter
def method_label(method):
    return METHOD_LABELS.get(method, (method or "").title())


@register.filter
def first_theme(destination):
    themes = getattr(destination, "theme_list", None) or []
    return themes[0] if themes else "culture"


@register.filter
def mask_email(email):
    if not email or "@" not in email:
        return email
    name, domain = email.split("@", 1)
    return f"{name[:2]}{'•' * max(len(name) - 2, 1)}@{domain}"


@register.filter
def initials(name):
    parts = [p for p in (name or "").split() if p]
    return "".join(p[0] for p in parts[:2]).upper() or "?"


HONORIFICS = {"mai", "baba", "amai", "sekuru", "gogo", "ambuya", "mbuya", "mr", "mrs", "ms", "dr", "babamukuru", "tete"}


@register.filter
def first_name(name):
    """'Mai Chipo Nyoni' -> 'Mai Chipo'; 'Sipho Ndlovu' -> 'Sipho'."""
    parts = (name or "Guest").split()
    if len(parts) > 1 and parts[0].lower().rstrip(".") in HONORIFICS:
        return " ".join(parts[:2])
    return parts[0]


@register.filter
def greeting(language):
    return {"sn": "Mhoro", "nd": "Sawubona"}.get(language, _("Welcome back"))


@register.filter
def pct(value, digits=0):
    try:
        return f"{float(value) * 100:.{int(digits)}f}%"
    except (TypeError, ValueError):
        return ""


@register.filter
def rate_pct(value):
    """Decimal rate (0.065) -> '6.5%'."""
    try:
        v = float(value) * 100
    except (TypeError, ValueError):
        return ""
    return f"{v:.1f}%".replace(".0%", "%")


@register.filter
def stars(value):
    try:
        n = int(round(float(value)))
    except (TypeError, ValueError):
        n = 0
    return format_html('<span class="stars" aria-label="{}">{}</span>', _("%(n)s out of 5") % {"n": n}, "★" * n + "☆" * (5 - n))


@register.filter
def split_list(value, sep=","):
    return [v.strip() for v in (value or "").split(sep) if v.strip()]


@register.simple_tag(takes_context=True)
def qs(context, **kwargs):
    """Rebuild the current query string with some keys replaced ('' removes a key)."""
    params = context["request"].GET.copy()
    for k, v in kwargs.items():
        if v in (None, ""):
            params.pop(k, None)
        else:
            params[k] = v
    encoded = params.urlencode()
    return f"?{encoded}" if encoded else "?"


@register.filter
def get_item(d, key):
    try:
        return d.get(key)
    except AttributeError:
        return None
