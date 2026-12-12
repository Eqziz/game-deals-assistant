"""Unit tests for multi-region & multi-currency catalog sources (no DB or live network)."""

import json
import pytest
import requests

from app.sources import catalog, epic, gog, steam, stores


class _FakeResp:
    def __init__(self, json_data=None, text="", status_code=200):
        self._json = json_data
        self.text = text
        self.status_code = status_code

    def json(self):
        return self._json

    def raise_for_status(self):
        if self.status_code >= 400:
            err = requests.HTTPError(f"HTTP {self.status_code}")
            err.response = self
            raise err


def test_steam_parse_price_us_and_kz():
    assert steam.parse_price("$19.99", currency="USD") == 19.99
    assert steam.parse_price("$1,299.99", currency="USD") == 1299.99
    assert steam.parse_price("Free", currency="USD") == 0.0
    assert steam.parse_price("Free to Play", currency="USD") == 0.0
    assert steam.parse_price("", currency="USD") is None
    assert steam.parse_price("N/A", currency="USD") is None
    assert steam.parse_price("Coming Soon", currency="USD") is None

    assert steam.parse_price("2 500 ₸", currency="KZT") == 2500.0
    assert steam.parse_price("12\xa0499,50 ₸", currency="KZT") == 12499.5
    assert steam.parse_price("1200 KZT", currency="KZT") == 1200.0
    assert steam.parse_price("5\u202f200 тг.", currency="KZT") == 5200.0
    assert steam.parse_price("Бесплатно", currency="KZT") == 0.0
    assert steam.parse_price("$9.99", currency="KZT") is None
    assert steam.parse_price("2 500 ₸", currency="USD") is None


def test_steam_fetch_deals_kz_and_missing_price_not_free(monkeypatch):
    html = """
    <a class="search_result_row" data-ds-appid="1145360" href="https://store.steampowered.com/app/1145360/Hades/">
      <span class="title">Hades</span>
      <span class="discount_pct">-50%</span>
      <span class="discount_original_price">6\xa0400 ₸</span>
      <span class="discount_final_price">3 200 ₸</span>
    </a>
    <a class="search_result_row" data-ds-appid="999001" href="https://store.steampowered.com/app/999001/Missing/">
      <span class="title">Missing Price Game</span>
      <span class="discount_pct">-50%</span>
      <span class="discount_original_price"></span>
      <span class="discount_final_price">Coming Soon</span>
    </a>
    <a class="search_result_row" data-ds-appid="999002" href="https://store.steampowered.com/app/999002/UsdLeak/">
      <span class="title">USD Leak Game</span>
      <span class="discount_pct">-50%</span>
      <span class="discount_original_price">$20.00</span>
      <span class="discount_final_price">$10.00</span>
    </a>
    <a class="search_result_row" data-ds-appid="999003" href="https://store.steampowered.com/app/999003/FreeGame/">
      <span class="title">Free Game</span>
      <span class="discount_pct">-100%</span>
      <span class="discount_original_price">1 000 ₸</span>
      <span class="discount_final_price">Бесплатно</span>
    </a>
    """

    captured_params = {}

    def fake_get(url, params=None, headers=None, timeout=15):
        captured_params.update(params or {})
        return _FakeResp({"success": 1, "total_count": 4, "start": 0, "results_html": html})

    monkeypatch.setattr(steam.requests, "get", fake_get)

    res = steam.fetch_steam_deals(min_discount=10, region="KZ")
    assert captured_params["cc"] == "kz"
    assert [d["title"] for d in res["deals"]] == ["Hades", "Free Game"]

    hades = res["deals"][0]
    assert hades["region"] == "KZ"
    assert hades["currency"] == "KZT"
    assert hades["sale_price_minor"] == 320000
    assert hades["normal_price_minor"] == 640000
    assert hades["sale_price"] == 3200.0
    assert hades["normal_price"] == 6400.0

    free_res = steam.fetch_steam_deals(min_discount=0, free_only=True, region="KZ")
    assert [d["title"] for d in free_res["deals"]] == ["Free Game"]
    assert free_res["deals"][0]["sale_price_minor"] == 0


def test_steam_fetch_app_price_cases(monkeypatch):
    def fake_get(url, params=None, headers=None, timeout=15):
        appid = params["appids"]
        cc = params["cc"]
        if appid == "1145360" and cc == "kz":
            return _FakeResp({
                "1145360": {
                    "success": True,
                    "data": {
                        "is_free": False,
                        "price_overview": {
                            "currency": "KZT",
                            "initial": 640000,
                            "final": 320000,
                            "discount_percent": 50,
                        },
                    },
                }
            })
        if appid == "1145360" and cc == "us":
            return _FakeResp({
                "1145360": {
                    "success": True,
                    "data": {
                        "is_free": False,
                        "price_overview": {
                            "currency": "USD",
                            "initial": 2499,
                            "final": 999,
                            "discount_percent": 60,
                        },
                    },
                }
            })
        if appid == "730":
            return _FakeResp({
                "730": {
                    "success": True,
                    "data": {"is_free": True},
                }
            })
        if appid == "555":
            return _FakeResp({
                "555": {
                    "success": True,
                    "data": {"is_free": False},
                }
            })
        if appid == "404":
            return _FakeResp({"404": {"success": False}})
        raise AssertionError((appid, cc))

    monkeypatch.setattr(steam.requests, "get", fake_get)

    kz = steam.fetch_steam_app_price("1145360", region="KZ")
    assert kz["currency"] == "KZT"
    assert kz["sale_price_minor"] == 320000
    assert kz["normal_price_minor"] == 640000
    assert kz["discount_percent"] == 50.0

    us = steam.fetch_steam_app_price("1145360", region="US")
    assert us["currency"] == "USD"
    assert us["sale_price_minor"] == 999

    # Mismatched currency returns None
    assert steam.fetch_steam_app_price("1145360", region="US", currency="KZT") is None

    # Free game without price_overview returns 0 minor units
    free_app = steam.fetch_steam_app_price("730", region="KZ")
    assert free_app is not None
    assert free_app["sale_price_minor"] == 0
    assert free_app["normal_price_minor"] == 0
    assert free_app["currency"] == "KZT"
    assert free_app["is_free"] is True

    # Missing price_overview and is_free=False MUST return None, never 0
    assert steam.fetch_steam_app_price("555", region="US") is None
    assert steam.fetch_steam_app_price("404", region="US") is None


def test_epic_decimals_null_price_and_region(monkeypatch):
    assert "currencyCode" in epic.EPIC_SEARCH_QUERY
    assert "decimals" in epic.EPIC_SEARCH_QUERY

    seen = {}

    def fake_post(url, json=None, headers=None, timeout=15):
        seen["variables"] = json["variables"]
        return _FakeResp({
            "data": {
                "Catalog": {
                    "searchStore": {
                        "elements": [
                            {
                                "id": "epic-kz-1",
                                "title": "Alan Wake 2",
                                "productSlug": "alan-wake-2",
                                "price": {
                                    "totalPrice": {
                                        "discountPrice": 5000,
                                        "originalPrice": 10000,
                                        "currencyCode": "KZT",
                                        "currencyInfo": {"decimals": 0},
                                    }
                                },
                            },
                            {
                                "id": "epic-null",
                                "title": "No Price Release",
                                "productSlug": "no-price",
                                "price": {
                                    "totalPrice": {
                                        "discountPrice": None,
                                        "originalPrice": 5000,
                                        "currencyCode": "KZT",
                                        "currencyInfo": {"decimals": 0},
                                    }
                                },
                            },
                            {
                                "id": "epic-usd-leak",
                                "title": "USD Leak",
                                "productSlug": "usd-leak",
                                "price": {
                                    "totalPrice": {
                                        "discountPrice": 999,
                                        "originalPrice": 1999,
                                        "currencyCode": "USD",
                                        "currencyInfo": {"decimals": 2},
                                    }
                                },
                            },
                        ],
                        "paging": {"count": 40, "total": 3},
                    }
                }
            }
        })

    def fake_get(url, params=None, headers=None, timeout=15):
        seen["promo_params"] = params
        return _FakeResp({"data": {"Catalog": {"searchStore": {"elements": []}}}})

    monkeypatch.setattr(epic.requests, "post", fake_post)
    monkeypatch.setattr(epic.requests, "get", fake_get)

    res = epic.fetch_epic_deals(min_discount=10, region="KZ")
    assert seen["variables"]["country"] == "KZ"
    assert seen["promo_params"]["country"] == "KZ"
    assert seen["promo_params"]["allowCountries"] == "KZ"
    assert len(res["deals"]) == 1
    d = res["deals"][0]
    assert d["title"] == "Alan Wake 2"
    assert d["region"] == "KZ"
    assert d["currency"] == "KZT"
    assert d["sale_price_minor"] == 500000
    assert d["normal_price_minor"] == 1000000
    assert d["sale_price"] == 5000.0
    assert d["normal_price"] == 10000.0

    # Ensure free_only never picks up discountPrice=None
    free_res = epic.fetch_epic_deals(min_discount=0, free_only=True, region="KZ")
    assert free_res["deals"] == []


def test_epic_decimals_two_and_400_handling(monkeypatch):
    monkeypatch.setattr(
        epic.requests,
        "post",
        lambda *a, **kw: _FakeResp(status_code=400),
    )
    res = epic.fetch_epic_deals(region="KZ")
    assert res == {"deals": [], "next_page": None}

    monkeypatch.setattr(
        epic.requests,
        "post",
        lambda *a, **kw: _FakeResp({
            "data": {
                "Catalog": {
                    "searchStore": {
                        "elements": [{
                            "id": "epic-us-1",
                            "title": "Control",
                            "productSlug": "control",
                            "price": {
                                "totalPrice": {
                                    "discountPrice": 749,
                                    "originalPrice": 2999,
                                    "currencyCode": "USD",
                                    "currencyInfo": {"decimals": 2},
                                }
                            },
                        }],
                        "paging": {"count": 40, "total": 1},
                    }
                }
            }
        }),
    )
    us = epic.fetch_epic_deals(region="US", max_discount=99)
    assert len(us["deals"]) == 1
    assert us["deals"][0]["currency"] == "USD"
    assert us["deals"][0]["sale_price_minor"] == 749
    assert us["deals"][0]["sale_price"] == 7.49


def test_gog_400_on_kzt_and_currency_filtering(monkeypatch):
    monkeypatch.setattr(
        gog.requests,
        "get",
        lambda *a, **kw: _FakeResp(status_code=400),
    )
    res = gog.fetch_gog_deals(region="KZ", currency="KZT")
    assert res == {"deals": [], "next_page": None}

    # If GOG returns USD while KZT was requested, filter it out cleanly
    monkeypatch.setattr(
        gog.requests,
        "get",
        lambda *a, **kw: _FakeResp({
            "pages": 1,
            "products": [
                {
                    "id": "1207658924",
                    "title": "Witcher 3",
                    "slug": "the_witcher_3",
                    "price": {
                        "finalMoney": {"amount": "9.99", "currency": "USD"},
                        "baseMoney": {"amount": "39.99", "currency": "USD"},
                        "discount": "-75%",
                    },
                },
                {
                    "id": "1207658925",
                    "title": "Cyberpunk 2077",
                    "slug": "cyberpunk_2077",
                    "price": {
                        "finalMoney": {"amount": None, "currency": "KZT"},
                        "baseMoney": {"amount": "10000.00", "currency": "KZT"},
                    },
                },
            ],
        }),
    )
    kz = gog.fetch_gog_deals(region="KZ", currency="KZT")
    assert kz["deals"] == []

    us = gog.fetch_gog_deals(region="US", currency="USD")
    assert len(us["deals"]) == 1
    assert us["deals"][0]["currency"] == "USD"
    assert us["deals"][0]["sale_price_minor"] == 999
    assert us["deals"][0]["normal_price_minor"] == 3999


def test_stores_thousands_separators_and_null_prices():
    assert stores._to_float("$1,299.99") == 1299.99
    assert stores._to_float("2 500 ₸", currency="KZT") == 2500.0
    assert stores._to_float("12\xa0499,50 ₸", currency="KZT") == 12499.5
    assert stores._to_float("Free") == 0.0
    assert stores._to_float("") is None
    assert stores._to_float(None) is None
    assert stores._to_float("N/A") is None
    assert stores._to_float("Coming Soon") is None


def test_xbox_market_kz_and_currency_isolation(monkeypatch):
    seen = {}

    def fake_get(url, params=None, headers=None, timeout=15):
        if "reco-public.rec.mp.microsoft.com" in url:
            seen["reco_market"] = params["Market"]
            return _FakeResp({"Items": [{"Id": "X1"}, {"Id": "X2"}], "PagingInfo": {"TotalItems": 2}})
        if "displaycatalog.mp.microsoft.com" in url:
            seen["cat_market"] = params["market"]
            return _FakeResp({
                "Products": [
                    {
                        "ProductId": "X1",
                        "LocalizedProperties": [{"ProductTitle": "Forza KZ", "Images": []}],
                        "DisplaySkuAvailabilities": [{
                            "Availabilities": [{
                                "OrderManagementData": {
                                    "Price": {"ListPrice": 4500.0, "MSRP": 9000.0, "CurrencyCode": "KZT"}
                                }
                            }]
                        }],
                    },
                    {
                        "ProductId": "X2",
                        "LocalizedProperties": [{"ProductTitle": "Forza USD", "Images": []}],
                        "DisplaySkuAvailabilities": [{
                            "Availabilities": [{
                                "OrderManagementData": {
                                    "Price": {"ListPrice": 19.99, "MSRP": 59.99, "CurrencyCode": "USD"}
                                }
                            }]
                        }],
                    },
                ]
            })
        raise AssertionError(url)

    monkeypatch.setattr(stores.requests, "get", fake_get)
    res = stores.fetch_xbox_deals(min_discount=10, region="KZ")
    assert seen["reco_market"] == "KZ"
    assert seen["cat_market"] == "KZ"
    assert [d["title"] for d in res["deals"]] == ["Forza KZ"]
    assert res["deals"][0]["currency"] == "KZT"
    assert res["deals"][0]["sale_price_minor"] == 450000

    # HTTP 400 on unsupported market returns empty cleanly
    monkeypatch.setattr(stores.requests, "get", lambda *a, **kw: _FakeResp(status_code=400))
    assert stores.fetch_xbox_deals(region="KZ") == {"deals": [], "next_page": None}


def test_us_only_stores_tag_region_currency_and_parse_thousands(monkeypatch):
    html = """
    <div class="game_cell" data-game_id="101">
      <a class="title game_link" href="https://dev.itch.io/bundle">Mega Pack</a>
      <div class="price_value">$1,299.99</div>
      <div class="price_original">$2,599.98</div>
      <div class="sale_tag">-50%</div>
    </div>
    <div class="game_cell" data-game_id="102">
      <a class="title game_link" href="https://dev.itch.io/tbd">TBD Game</a>
      <div class="price_value">N/A</div>
    </div>
    """
    monkeypatch.setattr(stores.requests, "get", lambda *a, **kw: _FakeResp(text=html))
    res = stores.fetch_itch_deals(min_discount=10)
    assert len(res["deals"]) == 1
    d = res["deals"][0]
    assert d["region"] == "US"
    assert d["currency"] == "USD"
    assert d["sale_price"] == 1299.99
    assert d["sale_price_minor"] == 129999
    assert d["normal_price_minor"] == 259998


def test_catalog_region_routing_and_strict_currency_isolation(monkeypatch):
    assert catalog.ALL_STORES == [
        "steam", "gog", "epic", "xbox", "playstation",
        "nintendo", "ea", "ubisoft", "battlenet", "itch",
    ]
    assert catalog.REGION_SUPPORTED_STORES == {"steam", "epic", "gog", "xbox"}
    assert catalog.US_ONLY_STORES == {"itch", "playstation", "nintendo", "ubisoft", "ea", "battlenet"}

    called = []

    def make_fetcher(name, deals):
        def _fn(**kwargs):
            called.append((name, kwargs.get("region"), kwargs.get("currency")))
            return {"deals": list(deals), "next_page": None}
        return _fn

    monkeypatch.setitem(
        catalog._STORE_FETCHERS,
        "steam",
        make_fetcher("steam", [
            {
                "title": "Steam KZ",
                "store_id": "steam",
                "store_name": "Steam",
                "region": "KZ",
                "currency": "KZT",
                "sale_price_minor": 250000,
                "normal_price_minor": 500000,
                "savings": 50,
                "deal_url": "https://store.steampowered.com/app/1",
            },
            {
                "title": "Steam Null",
                "store_id": "steam",
                "store_name": "Steam",
                "region": "KZ",
                "currency": "KZT",
                "sale_price": None,
                "sale_price_minor": None,
                "normal_price_minor": None,
                "savings": 50,
                "deal_url": "https://store.steampowered.com/app/2",
            },
            {
                "title": "Steam Free",
                "store_id": "steam",
                "store_name": "Steam",
                "region": "KZ",
                "currency": "KZT",
                "sale_price_minor": 0,
                "normal_price_minor": 100000,
                "savings": 100,
                "deal_url": "https://store.steampowered.com/app/3",
            },
        ]),
    )
    monkeypatch.setitem(
        catalog._STORE_FETCHERS,
        "epic",
        make_fetcher("epic", [
            {
                "title": "Epic Leaked USD",
                "store_id": "epic",
                "store_name": "Epic Games Store",
                "region": "KZ",
                "currency": "USD",
                "sale_price_minor": 999,
                "normal_price_minor": 1999,
                "savings": 50,
                "deal_url": "https://store.epicgames.com/p/leak",
            },
        ]),
    )
    monkeypatch.setitem(catalog._STORE_FETCHERS, "gog", make_fetcher("gog", []))
    monkeypatch.setitem(catalog._STORE_FETCHERS, "xbox", make_fetcher("xbox", []))
    for us_store in catalog.US_ONLY_STORES:
        monkeypatch.setitem(
            catalog._STORE_FETCHERS,
            us_store,
            make_fetcher(us_store, [{
                "title": f"{us_store} USD",
                "store_id": us_store,
                "store_name": us_store,
                "sale_price": 4.99,
                "normal_price": 9.99,
                "savings": 50,
                "deal_url": f"https://{us_store}.example/1",
            }]),
        )

    # US-only store explicitly selected under KZ returns empty without querying it
    itch_kz = catalog.fetch_catalog_deals(store_id="itch", region="KZ")
    assert itch_kz == {"deals": [], "next_page": None, "unavailable_stores": []}
    assert called == []

    # All-stores query under KZ only queries REGION_SUPPORTED_STORES and strips USD & None prices
    kz_all = catalog.fetch_catalog_deals(region="KZ")
    assert {name for name, _, _ in called} == {"steam", "epic", "gog", "xbox"}
    assert [d["title"] for d in kz_all["deals"]] == ["Steam Free", "Steam KZ"]
    for d in kz_all["deals"]:
        assert d["region"] == "KZ"
        assert d["currency"] == "KZT"
        assert isinstance(d["sale_price_minor"], int)
        assert isinstance(d["normal_price_minor"], int)

    # free_only=True only returns explicit 0, never None
    kz_free = catalog.fetch_catalog_deals(region="KZ", free_only=True)
    assert [d["title"] for d in kz_free["deals"]] == ["Steam Free"]

    # Invalid region/currency raises ValueError
    with pytest.raises(ValueError):
        catalog.fetch_catalog_deals(region="ZZ")
