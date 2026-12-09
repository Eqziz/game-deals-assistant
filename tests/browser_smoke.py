"""Run against a local app with python tests/browser_smoke.py [URL]."""
import asyncio
import os
import sys
from urllib.parse import parse_qs, urlsplit

from playwright.async_api import async_playwright, expect


async def check(browser, base_url, width, language):
    page = await browser.new_page(viewport={"width": width, "height": 900})
    await page.add_init_script(f"localStorage.setItem('language', '{language}')")
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    requests = []
    favorites = []
    accounts = [
        {
            "id": 7,
            "platform": "steam",
            "platform_user_id": "76561198000000000",
            "display_name": "SteamPlayer",
            "verified_at": "2026-12-09T10:00:00Z",
            "last_synced_at": "2026-12-09T10:00:00Z",
            "sync_error": None,
            "games_count": 2,
        },
        {
            "id": 8,
            "platform": "gog",
            "platform_user_id": "gog-42",
            "display_name": "GogPlayer",
            "verified_at": "2026-12-09T10:00:00Z",
            "last_synced_at": "2026-12-09T10:00:00Z",
            "sync_error": None,
            "games_count": 1,
        },
    ]
    owned_games = [
        {"id": 1, "platform": "steam", "platform_game_id": "1145360", "title": "Hades", "playtime_minutes": 180},
        {"id": 2, "platform": "gog", "platform_game_id": "1207", "title": "The Witcher 3", "playtime_minutes": 0},
    ]
    title = "The Long Expedition " + "X" * 72
    stale_started = asyncio.Event()
    stale_finished = asyncio.Event()

    async def api(route):
        req = route.request
        parts = urlsplit(req.url)
        status = 200
        if parts.path == "/api/me":
            data = {"authenticated": True, "user": {"name": "Player", "email": "player@example.org"}}
        elif parts.path == "/api/stores":
            data = {"all": [{"store_id": "steam", "store_name": "Steam"}, {"store_id": "gog", "store_name": "GOG"}]}
        elif parts.path == "/api/deals":
            query = {k: vals[0] for k, vals in parse_qs(parts.query).items()}
            requests.append(query)
            search = query.get("title")
            if search == "slow":
                stale_started.set()
                await stale_finished.wait()
            if search == "retry" and sum(r.get("title") == "retry" for r in requests) == 1:
                status, data = 503, {"detail": "Unavailable"}
            else:
                number = int(query.get("page", 0))
                deal = {"title": search or title, "deal_url": f"https://example.org/game/{number}",
                        "normal_price": 24.99, "sale_price": 4.99, "savings": 80,
                        "thumb": base_url + "/missing-image", "store_name": "Steam", "is_favorite": False}
                data = {"deals": [deal], "next_page": 1 if number == 0 else None, "unavailable_stores": []}
        elif parts.path == "/api/accounts/providers":
            data = [
                {"platform": "steam", "available": True, "library_sync_available": True},
                {"platform": "gog", "available": True, "library_sync_available": True},
            ]
        elif parts.path == "/api/accounts":
            data = list(accounts)
        elif parts.path == "/api/accounts/8" and req.method == "DELETE":
            accounts[:] = [a for a in accounts if a["id"] != 8]
            owned_games[:] = [g for g in owned_games if g["platform"] != "gog"]
            data = {"status": "deleted"}
        elif parts.path == "/api/owned-games":
            data = list(owned_games)
        elif parts.path in ("/api/library/sync", "/api/accounts/steam/sync"):
            # Simulate platform change: new game added on Steam!
            if not any(g["title"] == "Portal 2" for g in owned_games):
                owned_games.append({
                    "id": 3, "platform": "steam", "platform_game_id": "620", "title": "Portal 2", "playtime_minutes": 60,
                })
            for a in accounts:
                a["last_synced_at"] = "2099-01-01T00:00:00Z"
            data = {"status": "synced", "synced_platforms": ["steam", "gog"], "failed_platforms": [], "games_count": len(owned_games)}
        elif parts.path == "/api/favorites":
            if req.method == "POST":
                favorites.append({**req.post_data_json, "id": 1})
                data = {"status": "saved"}
            else:
                data = favorites
        else:
            data = []
        await route.fulfill(status=status, json=data)

    await page.route("**/api/**", api)
    await page.goto(base_url)
    heading = page.locator("#dealRows h3").first
    await expect(heading).to_have_text(title)
    assert await page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    await expect(page.locator("html")).to_have_attribute("lang", language)
    await expect(page.locator("#advanced")).to_be_hidden()

    opener = page.locator("#dealRows [data-action=target]").first
    await opener.click()
    await expect(page.locator("#targetPrice")).to_be_focused()
    await page.keyboard.press("Escape")
    await expect(opener).to_be_focused()
    await opener.click()
    await page.locator("#targetPrice").fill("4.99")
    await page.locator("#priceForm .primary").click()
    await expect(page.locator("#priceDialog")).to_be_hidden()
    assert favorites[0]["target_price"] == 4.99

    await page.locator("[data-preset=under5]").click()
    await page.locator("#store").select_option("steam")
    await page.locator("#query").fill("slow")
    await asyncio.wait_for(stale_started.wait(), 5)
    await page.locator("#query").fill("latest")
    await expect(heading).to_have_text("latest")
    stale_finished.set()
    await page.locator("#more").click()
    await expect(page.locator("#dealRows article")).to_have_count(2)
    assert requests[-1].items() >= {"page": "1", "title": "latest", "store_id": "steam", "max_price": "5"}.items()
    await page.locator("#query").fill("retry")
    retry = page.locator("#dealStatus button")
    await retry.click()
    await expect(heading).to_have_text("retry")

    await page.locator('nav a[href="#favorites"]').click()
    await expect(page.locator("#favoriteRows h3")).to_have_text(title)

    # Check multi-platform synchronized library (no manual form, platform tabs with icons)
    await page.locator('nav a[href="#library"]').click()
    await expect(page.locator("#manualForm")).to_have_count(0)
    await expect(page.locator("#libraryRows")).to_contain_text("Portal 2")
    await expect(page.locator("#libraryRows")).to_contain_text("The Witcher 3")
    await page.locator('#libraryTabs [data-platform="gog"]').click()
    await expect(page.locator("#libraryRows article")).to_have_count(1)
    await expect(page.locator("#libraryRows")).to_contain_text("The Witcher 3")
    await page.locator('#libraryTabs [data-platform=""]').click()

    # Unlink GOG in profiles -> GOG games disappear from library
    await page.goto(base_url + "/#sync")
    await expect(page.locator('nav a[href="#profiles"]')).to_have_attribute("aria-current", "page")
    assert page.url.endswith("#profiles")
    gog_row = page.locator('#profileRows article[data-platform="gog"]')
    await gog_row.get_by_role("button", name="Отвязать" if language == "ru" else "Unlink").click()
    await page.locator('nav a[href="#library"]').click()
    await expect(page.locator("#libraryRows")).not_to_contain_text("The Witcher 3")
    await expect(page.locator("#libraryRows")).to_contain_text("Hades")

    assert await page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert not errors, errors
    await page.close()


async def main():
    base_url = (sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8000").rstrip("/")
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(channel=os.getenv("BROWSER_CHANNEL", "chrome"))
        try:
            for width in (320, 768, 1280):
                for language in ("ru", "en"):
                    await check(browser, base_url, width, language)
                    print(f"OK {width}px {language}", flush=True)
        finally:
            await browser.close()


if __name__ == "__main__":
    asyncio.run(main())
