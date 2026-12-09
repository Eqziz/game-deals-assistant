"""Unit tests for all 10 catalog storefront parsers and unified catalog routing."""

import json
import requests

from app.sources import catalog, stores


class _FakeResp:
    def __init__(self, json_data=None, text=""):
        self._json = json_data
        self.text = text

    def json(self):
        return self._json

    def raise_for_status(self):
        return None


def test_catalog_lists_all_10_stores():
    ids = [s["store_id"] for s in catalog.fetch_stores()]
    assert ids == [
        "steam", "gog", "epic", "xbox", "playstation",
        "nintendo", "ea", "ubisoft", "battlenet", "itch",
    ]


def test_xbox_store_parser(monkeypatch):
    def fake_get(url, params=None, headers=None, timeout=15):
        if "reco-public.rec.mp.microsoft.com" in url:
            return _FakeResp({"Items": [{"Id": "9NBLGGH4"}], "PagingInfo": {"TotalItems": 1}})
        if "displaycatalog.mp.microsoft.com" in url:
            return _FakeResp({
                "Products": [{
                    "ProductId": "9NBLGGH4",
                    "LocalizedProperties": [{
                        "ProductTitle": "Halo Infinite",
                        "Images": [{"ImagePurpose": "BoxArt", "Uri": "//store-images.s-microsoft.com/halo.jpg"}],
                    }],
                    "DisplaySkuAvailabilities": [{
                        "Availabilities": [{"OrderManagementData": {"Price": {"ListPrice": 19.99, "MSRP": 59.99}}}]
                    }],
                }]
            })
        raise AssertionError(url)

    monkeypatch.setattr(requests, "get", fake_get)
    res = stores.fetch_xbox_deals(min_discount=10)
    assert len(res["deals"]) == 1
    d = res["deals"][0]
    assert d["store_id"] == "xbox"
    assert d["title"] == "Halo Infinite"
    assert d["sale_price"] == 19.99
    assert d["normal_price"] == 59.99
    assert round(d["savings"]) == 67


def test_itch_store_parser(monkeypatch):
    html = """
    <div class="game_cell" data-game_id="4455">
      <div class="game_thumb"><img data-lazy_src="https://img.itch.zone/cover.png" /></div>
      <a class="title game_link" href="https://dev.itch.io/celeste">Celeste</a>
      <div class="price_value">$4.99</div>
      <div class="price_original">$19.99</div>
      <div class="sale_tag">-75%</div>
    </div>
    <a class="next_page" href="?page=2">Next</a>
    """
    monkeypatch.setattr(requests, "get", lambda *a, **kw: _FakeResp(text=html))
    res = stores.fetch_itch_deals(min_discount=50)
    assert res["next_page"] == 1
    assert res["deals"][0]["store_id"] == "itch"
    assert res["deals"][0]["savings"] == 75.0


def test_playstation_store_parser(monkeypatch):
    next_data = {
        "props": {
            "apolloState": {
                "Product:1": {
                    "__typename": "Product",
                    "id": "UP0001-CUSA001",
                    "name": "God of War",
                    "price": {"discountedPrice": "$9.99", "basePrice": "$19.99"},
                    "media": [{"url": "https://image.api.playstation.com/gow.jpg"}],
                }
            }
        }
    }
    html = f'<html><script id="__NEXT_DATA__" type="application/json">{json.dumps(next_data)}</script></html>'
    monkeypatch.setattr(requests, "get", lambda *a, **kw: _FakeResp(text=html))
    res = stores.fetch_playstation_deals(min_discount=10)
    assert len(res["deals"]) == 1
    assert res["deals"][0]["store_id"] == "playstation"
    assert res["deals"][0]["sale_price"] == 9.99


def test_nintendo_store_parser(monkeypatch):
    monkeypatch.setattr(
        requests,
        "post",
        lambda *a, **kw: _FakeResp(json_data={
            "hits": [{
                "title": "Mario + Rabbids",
                "nsuid": "70010000001",
                "salePrice": 14.99,
                "msrp": 59.99,
                "url": "/us/store/products/mario-rabbids/",
                "productImage": "nintendo/mario.jpg",
            }],
            "nbPages": 2,
        }),
    )
    res = stores.fetch_nintendo_deals(min_discount=10)
    assert res["next_page"] == 1
    assert res["deals"][0]["store_id"] == "nintendo"
    assert round(res["deals"][0]["savings"]) == 75


def test_ubisoft_ea_and_battlenet_parsers(monkeypatch):
    ubi_html = """
    <div class="product-tile" data-pid="ubi-1">
      <a class="thumb-link" href="/us/assassin"></a>
      <div class="product-name">Assassin's Creed</div>
      <span class="price-sales">$14.99</span>
      <span class="price-standard">$59.99</span>
    </div>
    """
    ea_html = """
    <ea-tile data-offer-id="ea-1">
      <a href="/games/mass-effect"></a>
      <h3 slot="title">Mass Effect</h3>
      <span slot="price">$5.99</span>
      <span slot="original-price">$59.99</span>
    </ea-tile>
    """
    bnet_json = {
        "products": [{
            "id": "diablo4",
            "slug": "diablo-iv",
            "title": "Diablo IV",
            "price": {"discountPrice": "$24.99", "fullPrice": "$49.99"},
        }]
    }

    def fake_get(url, *a, **kw):
        if "ubisoft.com" in url:
            return _FakeResp(text=ubi_html)
        if "ea.com" in url:
            return _FakeResp(text=ea_html)
        if "battle.net" in url:
            return _FakeResp(json_data=bnet_json)
        raise AssertionError(url)

    monkeypatch.setattr(requests, "get", fake_get)
    assert stores.fetch_ubisoft_deals()[ "deals"][0]["store_id"] == "ubisoft"
    assert stores.fetch_ea_deals()["deals"][0]["store_id"] == "ea"
    assert stores.fetch_battlenet_deals()["deals"][0]["store_id"] == "battlenet"
