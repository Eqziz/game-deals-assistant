"""Canonical money, region, currency, and product-identity utilities."""

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import math
import re
from typing import Optional, Union

REGION_CURRENCY_MAP = {
    "US": "USD",
    "KZ": "KZT",
}

SUPPORTED_REGIONS = set(REGION_CURRENCY_MAP.keys())
SUPPORTED_CURRENCIES = set(REGION_CURRENCY_MAP.values())

_FREE_LABELS = {"free", "free to play", "free-to-play", "бесплатно"}
_MISSING_LABELS = {"", "n/a", "na", "--", "-", "tbd", "coming soon", "unavailable", "price unavailable"}

_STEAM_APP_URL_RE = re.compile(r"/app/(\d+)")
_BOTH_SEPS_RE = re.compile(r"^\d+(?:[.,]\d+)*([.,])(\d{1,2})$")
_THOUSANDS_COMMA_RE = re.compile(r"^\d{1,3}(?:,\d{3})+$")
_THOUSANDS_DOT_RE = re.compile(r"^\d{1,3}(?:\.\d{3})+$")
_DECIMAL_COMMA_RE = re.compile(r"^\d+(?:,\d{3})*,\d{1,2}$")
_DECIMAL_DOT_RE = re.compile(r"^\d+(?:\.\d{1,2})?$")
_USD_MARKER_RE = re.compile(r"(?:us\$|\$|usd)", re.IGNORECASE)
_KZT_MARKER_RE = re.compile(r"(?:₸|kzt|тг\.?)", re.IGNORECASE)
_OTHER_CURRENCY_RE = re.compile(r"(?:€|£|₽|¥|eur|gbp|rub|jpy|cny|uah|byn)", re.IGNORECASE)
_CURRENCY_STRIP_MAP = {
    "USD": _USD_MARKER_RE,
    "KZT": _KZT_MARKER_RE,
}
_CONFLICTING_CURRENCY_MAP = {
    "USD": _KZT_MARKER_RE,
    "KZT": _USD_MARKER_RE,
}


def normalize_region(value: Optional[str]) -> str:
    """Normalize and validate region code (defaults to 'US')."""
    if value is None or not str(value).strip():
        return "US"
    region = str(value).strip().upper()
    if region not in SUPPORTED_REGIONS:
        raise ValueError(f"Unsupported region: {value!r}")
    return region


def normalize_currency(value: Optional[str], region: Optional[str] = None) -> str:
    """Normalize and validate currency code (defaults from region)."""
    if value is None or not str(value).strip():
        return REGION_CURRENCY_MAP[normalize_region(region)]
    currency = str(value).strip().upper()
    if currency not in SUPPORTED_CURRENCIES:
        raise ValueError(f"Unsupported currency: {value!r}")
    return currency


def to_minor_units(value: Union[int, float, str, Decimal, None]) -> Optional[int]:
    """Convert major currency units to non-negative integer minor units (divisor 100)."""
    if value is None:
        return None
    if isinstance(value, bool):
        raise ValueError("Boolean is not a valid monetary amount")
    if isinstance(value, float) and not math.isfinite(value):
        raise ValueError("Monetary amount must be finite")
    try:
        dec = value if isinstance(value, Decimal) else Decimal(str(value).strip())
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"Invalid monetary amount: {value!r}") from exc
    if not dec.is_finite():
        raise ValueError("Monetary amount must be finite")
    if dec < 0:
        raise ValueError("Monetary amount cannot be negative")
    minor = int((dec * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    return minor


def minor_to_major(minor: Optional[int]) -> Optional[float]:
    """Convert integer minor units (divisor 100) to major float units."""
    if minor is None:
        return None
    return round(int(minor) / 100, 2)


def parse_store_price_minor(text: Union[str, int, float, Decimal, None], currency: str = "USD") -> Optional[int]:
    """
    Parse a storefront price string into minor units (divisor 100).

    Explicit free labels or zero amounts return 0; missing/unparseable values or
    conflicting currency markers return None.
    """
    norm_currency = normalize_currency(currency)
    if text is None:
        return None
    if isinstance(text, bool):
        return None
    if isinstance(text, (int, float, Decimal)):
        try:
            return to_minor_units(text)
        except ValueError:
            return None

    normalized = re.sub(r"[\s\xa0\u202f]+", " ", str(text)).strip()
    lowered = normalized.lower()
    if lowered in _MISSING_LABELS:
        return None
    if lowered in _FREE_LABELS:
        return 0

    if "-" in normalized:
        return None

    if _OTHER_CURRENCY_RE.search(normalized) or _CONFLICTING_CURRENCY_MAP[norm_currency].search(normalized):
        return None

    cleaned = _CURRENCY_STRIP_MAP[norm_currency].sub("", normalized)
    cleaned = re.sub(r"[\s\xa0\u202f]+", "", cleaned)
    if not cleaned:
        return None

    if not re.fullmatch(r"[0-9.,]+", cleaned) or not any(ch.isdigit() for ch in cleaned):
        return None

    has_comma = "," in cleaned
    has_dot = "." in cleaned

    numeric_str: Optional[str] = None

    if has_comma and has_dot:
        match = _BOTH_SEPS_RE.fullmatch(cleaned)
        if not match:
            return None
        dec_sep = match.group(1)
        other_sep = "." if dec_sep == "," else ","
        head, tail = cleaned.rsplit(dec_sep, 1)
        if dec_sep in head:
            return None
        head_stripped = head.replace(other_sep, "")
        if not head_stripped.isdigit():
            return None
        numeric_str = f"{head_stripped}.{tail}"
    elif has_comma:
        if _DECIMAL_COMMA_RE.fullmatch(cleaned):
            head, tail = cleaned.rsplit(",", 1)
            numeric_str = f"{head.replace(',', '')}.{tail}"
        elif _THOUSANDS_COMMA_RE.fullmatch(cleaned):
            numeric_str = cleaned.replace(",", "")
        else:
            return None
    elif has_dot:
        if _DECIMAL_DOT_RE.fullmatch(cleaned):
            numeric_str = cleaned
        elif _THOUSANDS_DOT_RE.fullmatch(cleaned):
            numeric_str = cleaned.replace(".", "")
        else:
            return None
    else:
        numeric_str = cleaned

    try:
        return to_minor_units(Decimal(numeric_str))
    except (InvalidOperation, ValueError):
        return None


def derive_store_id(store_id: Optional[str], store_name: Optional[str]) -> str:
    """Resolve canonical store_id from explicit store_id or store_name."""
    if store_id and str(store_id).strip():
        return str(store_id).strip().lower()
    name = (store_name or "").strip().lower()
    if "steam" in name:
        return "steam"
    if "gog" in name:
        return "gog"
    if "epic" in name:
        return "epic"
    if "xbox" in name:
        return "xbox"
    if "playstation" in name:
        return "playstation"
    if "nintendo" in name:
        return "nintendo"
    if "ubisoft" in name:
        return "ubisoft"
    if "battle.net" in name or "battlenet" in name:
        return "battlenet"
    if "itch" in name:
        return "itch"
    if name == "ea":
        return "ea"
    return "unknown"


def extract_external_id(
    store_id: Optional[str],
    platform_game_id: Optional[str],
    steam_app_id: Optional[str],
    deal_url: Optional[str],
) -> str:
    """Compute canonical product external_id for deduplicating deals into products."""
    raw_id = platform_game_id if platform_game_id not in (None, "") else steam_app_id
    if raw_id is not None and str(raw_id).strip():
        return str(raw_id).strip()

    url = str(deal_url or "").strip()
    effective_store = (store_id or "").strip().lower()
    if effective_store == "steam" or "store.steampowered.com" in url.lower():
        match = _STEAM_APP_URL_RE.search(url)
        if match:
            return match.group(1)

    return url.split("?", 1)[0].rstrip("/")
