"""Exercise bookmarkable sequences and the queue against Vite on port 5173."""

import asyncio
import re
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from playwright.async_api import BrowserContext, Page, Route, async_playwright, expect

from check_library_browser import sortable_track
from check_visualizer_browser import test_audio


async def mock_library(context: BrowserContext, songs: list[dict[str, object]]) -> None:
    async def library(route: Route) -> None:
        offset = int(parse_qs(urlparse(route.request.url).query)["offset"][0])
        if offset:
            await asyncio.sleep(0.15)
        end = min(offset + 48, len(songs))
        await route.fulfill(json={
            "jobs": songs[offset:end], "total": len(songs),
            "next_offset": end if end < len(songs) else None,
        })

    await context.route("**/library?*", library)
    await context.route("**/audio/*", lambda route: route.fulfill(
        content_type="audio/wav", body=test_audio(),
    ))
    await context.route("**/jobs/*/thumbnail", lambda route: route.fulfill(
        content_type="image/svg+xml", body="""
        <svg xmlns="http://www.w3.org/2000/svg" width="1600" height="900">
          <defs><linearGradient id="g" x2="1" y2="1">
            <stop stop-color="#2a2860"/><stop offset="1" stop-color="#be736b"/>
          </linearGradient></defs>
          <rect width="1600" height="900" fill="url(#g)"/>
          <circle cx="800" cy="430" r="220" fill="#f3ceb1"/>
          <text x="800" y="770" text-anchor="middle" fill="white"
            font-size="64" font-family="sans-serif">AFTER HOURS</text>
        </svg>""",
    ))


async def queue_titles(page: Page, state: str = "upcoming") -> list[str]:
    return await page.locator(
        f'#queue-tracks [data-queue-state="{state}"] button',
    ).all_text_contents()


async def check_queue_navigation(page: Page) -> None:
    press = page.keyboard.press
    panel = page.locator("#playback-queue")
    current = panel.locator('[aria-current="true"]')
    cards = page.locator("[data-library-card]")
    search = page.get_by_role("textbox", name="Search tracks")
    await search.fill("")
    await press("q")
    await expect(search).to_have_value("q")
    await expect(panel).to_have_count(0)
    await press("Escape")
    await press("ArrowDown")
    await press("Shift+q")
    await expect(panel).to_have_count(0)
    await press("Enter")
    await press("q")
    await expect(current).to_be_focused()
    await expect(current).to_contain_text("Track 0064")
    await press("ArrowLeft")
    await expect(cards.first).to_be_focused()
    for _ in range(2):
        await press("ArrowRight")
    await expect(cards.nth(2)).to_be_focused()
    await press("ArrowRight")
    await expect(current).to_be_focused()
    await press("ArrowDown")
    upcoming = panel.locator('[data-queue-state="upcoming"] button')
    await expect(upcoming.first).to_be_focused()
    await expect(upcoming.first).to_have_css("outline-style", "solid")
    await page.screenshot(path="dist/queue-keyboard.png", animations="disabled")
    await press("ArrowLeft")
    await expect(cards.nth(2)).to_be_focused()
    await press("ArrowRight")
    await expect(upcoming.first).to_be_focused()
    await press("Tab")
    await expect(panel.get_by_role("button", name="Show more songs")).to_be_focused()
    await press("Shift+Tab")
    await expect(upcoming.first).to_be_focused()
    for _ in range(40):
        await press("ArrowDown")
    await expect(upcoming.nth(40)).to_be_focused()
    await expect(upcoming.nth(40)).to_be_in_viewport()
    await expect(current).to_contain_text("Track 0064")
    await press("Enter")
    await expect(current).to_contain_text("Track 0023")
    await expect(current).to_be_focused()
    for _ in range(6):
        await press("ArrowUp")
    past = panel.locator('[data-queue-state="past"] button')
    await expect(past.nth(-6)).to_be_focused()
    await expect(past.nth(-6)).to_be_in_viewport()
    await press("Enter")
    await expect(current).to_contain_text("Track 0029")
    await expect(current).to_be_focused()
    await press("q")
    await expect(panel).to_have_count(0)
    await expect(cards.nth(2)).to_be_focused()


async def main() -> None:
    songs = [sortable_track(index) for index in range(65)]
    songs[0]["artist"] = "Night Ensemble"
    songs[1]["artist"] = "Māra"
    songs.append({**sortable_track(65), "status": "failed"})
    errors: list[str] = []
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(headless=True, channel="msedge")
        context = await browser.new_context(viewport={"width": 1600, "height": 1000})
        await mock_library(context, songs)
        page = await context.new_page()
        page.on("pageerror", lambda error: errors.append(str(error)))
        await page.goto("http://127.0.0.1:5173/?campaign=queue-test")
        sort = page.get_by_role("combobox", name="Sort")
        await expect(sort).to_have_value("newest")
        await page.get_by_role("button", name="Show playback queue").click()
        panel = page.get_by_role("complementary", name="Playback queue")
        await expect(panel.get_by_text("Your queue starts here")).to_be_visible()
        await page.get_by_role("button", name="Close playback queue").click()
        await expect(page.get_by_role("button", name="Show playback queue")).to_be_focused()
        await expect(page.get_by_text("65 matching songs", exact=True)).to_be_visible()
        await page.get_by_role("button", name="Show more tracks").click()
        await page.get_by_role("heading", name="Track 0060", exact=True).click()
        await page.get_by_role("button", name="Autoplay", exact=True).click()
        await page.get_by_role("button", name="Repeat off", exact=True).click()
        await page.get_by_role("button", name="Shuffle", exact=True).click()
        await page.get_by_role("button", name="Next song", exact=True).click()
        await page.get_by_role("button", name="Next song", exact=True).click()
        await page.get_by_role("button", name="Show playback queue").click()
        await expect(panel).to_be_visible()
        await expect(panel.get_by_role("tab")).to_have_count(0)
        await expect(panel.locator('[data-queue-state="upcoming"]')).to_have_count(40)
        await expect(panel.locator('[data-queue-state="past"]')).to_have_count(2)
        await expect(panel.locator('[aria-current="true"]')).to_have_count(1)
        assert await panel.locator("ol > li").evaluate_all(
            "rows => rows.map(row => row.dataset.queueState)",
        ) == ["past", "past", "current"] + ["upcoming"] * 40
        initial_queue = await queue_titles(page)
        source = await page.locator("audio").get_attribute("src")
        bookmark = page.url
        params = parse_qs(urlparse(bookmark).query)
        assert params["shuffle"] == ["1"] and params["autoplay"] == ["1"]
        assert params["repeat"] == ["queue"]
        assert params["sort"] == ["newest"]
        assert params["anchor"] == [songs[60]["url"]] and params["position"] == ["2"]
        assert params["campaign"] == ["queue-test"]
        saved_history = await queue_titles(page, "past")
        await panel.get_by_role("button", name="Show more songs").click()
        await expect(panel.locator('[data-queue-state="upcoming"]')).to_have_count(64)
        names = await panel.locator('[data-queue-state="upcoming"] button').evaluate_all(
            "buttons => buttons.map(button => button.getAttribute('aria-label'))",
        )
        assert len(set(names)) == 64
        next_name = names[0]
        await panel.get_by_role("button", name=next_name, exact=True).click()
        expected_next = await page.locator("audio").get_attribute("src")

        # A fresh browser context proves the URL contains all state, without local storage.
        fresh = await browser.new_context(viewport={"width": 1600, "height": 1000})
        restarted_songs = [
            {**song, "id": f"restarted-{index}"}
            for index, song in enumerate(reversed(songs))
        ]
        await mock_library(fresh, restarted_songs)
        restored = await fresh.new_page()
        restored.on("pageerror", lambda error: errors.append(str(error)))
        await restored.goto(bookmark)
        await expect(restored.get_by_role("combobox", name="Sort")).to_have_value("newest")
        await expect(restored.locator("audio")).to_have_attribute("src", source or "")
        await expect(restored.get_by_role("button", name="Repeat queue", exact=True)).to_be_visible()
        await expect(restored.get_by_role("button", name="Next song")).to_be_enabled()
        await expect(
            restored.get_by_role("button", name="Autoplay", exact=True),
        ).to_have_attribute("aria-pressed", "true")
        await expect(
            restored.get_by_role("button", name="Shuffle", exact=True),
        ).to_have_attribute("aria-pressed", "true")
        await restored.get_by_role("button", name="Show playback queue").click()
        assert await queue_titles(restored) == initial_queue
        assert await queue_titles(restored, "past") == saved_history
        await restored.get_by_role("button", name="Next song", exact=True).click()
        await expect(restored.locator("audio")).to_have_attribute("src", expected_next or "")
        await restored.get_by_role("button", name="Previous song", exact=True).click()
        await expect(restored.locator("audio")).to_have_attribute("src", source or "")
        await restored.locator('[data-queue-state="past"]').get_by_role(
            "button", name="Play Track 0060", exact=True,
        ).click()
        await expect(restored.locator("audio")).to_have_attribute(
            "src", "http://127.0.0.1:5173/audio/Track%200060",
        )
        await restored.get_by_role("button", name="Next song", exact=True).click()
        await restored.get_by_role("button", name="Next song", exact=True).click()
        await expect(restored.locator("audio")).to_have_attribute("src", source or "")
        await restored.get_by_role("button", name="Close playback queue").click()
        await restored.get_by_role("button", name="Expand artwork", exact=True).click()
        await restored.get_by_role("button", name="Show playback queue").click()
        view = restored.get_by_role("region", name="Expanded artwork")
        bounds = await view.bounding_box()
        queue_bounds = await restored.locator("#playback-queue").bounding_box()
        assert bounds and queue_bounds and bounds["x"] + bounds["width"] <= queue_bounds["x"] + 1
        Path("dist").mkdir(exist_ok=True)
        await restored.screenshot(path="dist/playback-queue-desktop.png", animations="disabled")
        await restored.keyboard.press("Escape")
        await expect(restored.locator("#playback-queue")).to_have_count(0)
        await expect(view).to_be_visible()
        await restored.get_by_role("button", name="Show playback queue").click()
        await restored.set_viewport_size({"width": 390, "height": 844})
        await expect(
            restored.get_by_role("button", name="Close playback queue"),
        ).to_be_in_viewport()
        await expect(
            restored.get_by_role("button", name="Next song", exact=True),
        ).to_be_in_viewport()
        await restored.screenshot(path="dist/playback-queue-mobile.png", animations="disabled")
        assert await restored.evaluate(
            "document.documentElement.scrollWidth <= innerWidth",
        )
        current = restored.locator('#queue-tracks [aria-current="true"]')
        await expect(current).to_be_in_viewport()
        await restored.locator("#queue-tracks").evaluate(
            "list => { list.scrollTop = list.scrollHeight; }",
        )
        await expect(current).not_to_be_in_viewport()
        await restored.get_by_role("button", name="Jump to current song").click()
        await expect(current).to_be_in_viewport()
        scroll_position = await restored.evaluate("window.scrollY")
        for _ in range(20):
            await restored.get_by_role("button", name="Next song", exact=True).click()
            await expect(current).to_be_in_viewport()
        await expect(restored.locator('[data-queue-state="past"]')).to_have_count(5)
        await restored.get_by_role("button", name="Show earlier songs").click()
        await expect(restored.locator('[data-queue-state="past"]')).to_have_count(22)
        await restored.get_by_role("button", name="Jump to current song").click()
        await expect(current).to_be_in_viewport()
        assert await restored.evaluate("window.scrollY") == scroll_position
        await restored.locator('[data-queue-state="past"] button').first.focus()
        await restored.keyboard.press("Enter")
        await expect(restored.locator("audio")).to_have_attribute(
            "src", "http://127.0.0.1:5173/audio/Track%200060",
        )
        await restored.keyboard.press("Escape")
        await restored.keyboard.press("Escape")
        await restored.get_by_role("textbox", name="Search tracks").fill("Track 006")
        await expect(restored.get_by_text("6 matching songs", exact=True)).to_be_visible()
        await restored.locator("#statusFilter").select_option("all")
        filtered_bookmark = restored.url
        await restored.reload()
        await expect(
            restored.get_by_role("textbox", name="Search tracks"),
        ).to_have_value("Track 006")
        await expect(restored.locator("#statusFilter")).to_have_value("all")
        await expect(restored.get_by_text("6 matching songs", exact=True)).to_be_visible()
        assert parse_qs(urlparse(filtered_bookmark).query)["q"] == ["Track 006"]
        await restored.get_by_role("textbox", name="Search tracks").fill("no matches")
        await expect(restored.get_by_role("button", name="Next song")).to_be_disabled()
        await restored.get_by_role("button", name="Show playback queue").click()
        await expect(restored.get_by_text("Nothing up next", exact=True)).to_be_visible()

        # Navigation events restore mode and filters, while preserving unrelated URL state.
        await restored.evaluate("""url => {
            history.pushState(null, '', url + '#diagnostics');
            dispatchEvent(new PopStateEvent('popstate'));
        }""", bookmark)
        await expect(restored.get_by_role("textbox", name="Search tracks")).to_have_value("")
        await expect(restored.get_by_role("button", name="Next song")).to_be_enabled()
        assert urlparse(restored.url).fragment == "diagnostics"
        await restored.goto(
            "http://127.0.0.1:5173/?shuffle=wat&position=NaN"
            "&seed=Infinity&status=bad&track=missing",
        )
        await expect(restored.get_by_text("65 matching songs", exact=True)).to_be_visible()
        await expect(restored.get_by_role("combobox", name="Sort")).to_have_value("library")
        await expect(
            restored.get_by_role("button", name="Shuffle", exact=True),
        ).to_have_attribute("aria-pressed", "false")
        await restored.get_by_role("button", name="Next song", exact=True).click()
        await expect(restored.locator("audio")).to_have_attribute(
            "src", "http://127.0.0.1:5173/audio/Track%200064",
        )

        await page.goto("http://127.0.0.1:5173/?campaign=queue-test")
        await expect(sort).to_have_value("newest")
        await sort.select_option("library")
        await expect(page).to_have_url(re.compile(r"[?&]sort=library(?:[&#]|$)"))
        search = page.get_by_role("textbox", name="Search tracks")
        await search.fill("NIGHT ensemble")
        await expect(page.get_by_text("1 matching song", exact=True)).to_be_visible()
        await search.fill("night 0000")
        await page.get_by_role("heading", name="Track 0000", exact=True).click()
        await expect(page.get_by_text("1 matching song", exact=True)).to_be_visible()
        await page.locator("#statusFilter").select_option("all")
        await page.get_by_role("button", name="Clear search").click()
        await expect(search).to_have_value("")
        await expect(search).to_be_focused()
        await expect(page.locator("#statusFilter")).to_have_value("all")
        await expect(page.get_by_text("65 matching songs", exact=True)).to_be_visible()
        assert "q" not in parse_qs(urlparse(page.url).query)

        await page.get_by_role("button", name="Show playback queue").click()
        await expect(panel.locator('[data-queue-state="current"]')).to_contain_text("Night Ensemble")
        await expect(panel.get_by_role("button", name="Play Track 0001 by Māra")).to_be_visible()
        await page.get_by_role("button", name="Next song", exact=True).click()
        await expect(panel.locator('[data-queue-state="past"]')).to_contain_text("Night Ensemble")
        await expect(panel.locator('[data-queue-state="current"]')).to_contain_text("Māra")
        preview = page.get_by_role("region", name="Live music preview")
        await expect(preview.get_by_text("Māra", exact=True)).to_be_visible()
        await page.get_by_role("button", name="Expand visualizer").click()
        visualizer = page.get_by_role("dialog", name="Music visualizer")
        await expect(visualizer.get_by_text("Māra", exact=True)).to_be_visible()
        await visualizer.get_by_role("button", name="Close visualizer").click()

        await search.fill("MĀRA")
        await page.get_by_role("button", name="Expand artwork").click()
        artwork = page.get_by_role("region", name="Expanded artwork")
        await expect(artwork.get_by_text("Māra", exact=True)).to_be_visible()
        await page.get_by_role("button", name="Health and logs").click()
        diagnostics = page.get_by_role("region", name="Health and resource usage")
        await expect(diagnostics).to_be_visible()
        playing = await page.locator("audio").get_attribute("src")
        await page.get_by_role("button", name="twitch-spy home").click()
        await expect(diagnostics).to_have_count(0)
        await expect(panel).to_have_count(0)
        await expect(search).to_have_value("")
        await expect(page.locator("#statusFilter")).to_have_value("finished")
        await expect(page.locator("audio")).to_have_attribute("src", playing or "")
        home_url = urlparse(page.url)
        assert not home_url.fragment
        assert parse_qs(home_url.query)["campaign"] == ["queue-test"]

        await page.get_by_role("button", name="Expand artwork").click()
        await page.get_by_role("button", name="twitch-spy home").click()
        await expect(artwork).to_have_count(0)
        await sort.select_option("shortest")
        await expect(page.locator("audio")).to_have_attribute("src", playing or "")
        await expect(page).to_have_url(re.compile(r"[?&]sort=shortest(?:[&#]|$)"))
        await page.reload()
        await expect(sort).to_have_value("shortest")
        await page.get_by_role("heading", name="Track 0064", exact=True).click()
        await page.get_by_role("button", name="Next song", exact=True).click()
        await expect(page.locator("audio")).to_have_attribute(
            "src", "http://127.0.0.1:5173/audio/Track%200063",
        )
        await page.get_by_role("button", name="Show playback queue").click()
        await search.fill("Track 00")
        await search.dispatch_event("keydown", {"key": "Escape", "isComposing": True})
        await search.press("Shift+Escape")
        await expect(search).to_have_value("Track 00")
        await expect(panel).to_be_visible()
        await search.press("ArrowDown")
        cards = page.locator('[class*="gridContainer"] > [role="button"]')
        await expect(cards.first).to_be_focused()
        for _ in range(4):
            await page.keyboard.press("ArrowDown")
        await expect(cards.nth(12)).to_be_focused()
        tile = await cards.nth(12).bounding_box()
        dock = await page.locator('[class*="nowPlayingDock"]').bounding_box()
        assert tile and dock and tile["y"] + tile["height"] < dock["y"]
        await page.keyboard.press("Enter")
        await expect(panel.locator('[data-queue-state="current"]')).to_contain_text("Track 0052")
        await page.keyboard.press("ArrowRight")
        await expect(cards.nth(13)).to_be_focused()
        await expect(cards.nth(13)).to_have_css("outline-style", "solid")
        await page.screenshot(path="dist/library-keyboard.png", animations="disabled")
        await page.keyboard.press("/")
        await page.keyboard.press("Escape")
        await expect(search).to_have_value("")
        await expect(search).to_be_focused()
        await expect(sort).to_have_value("shortest")
        await expect(panel.locator('[data-queue-state="current"]')).to_contain_text("Track 0052")
        await page.keyboard.press("Escape")
        await expect(panel).to_have_count(0)
        await check_queue_navigation(page)
        assert not errors, errors
        await browser.close()
    print(
        "Passed: fresh-context URL restore, restarted library IDs, stable shuffle "
        "and history, unified timeline, current-song scrolling, queue jumps, "
        "filters, malformed URLs, desktop/mobile layout, "
        "Escape and keyboard focus, artist display and search, clear search and home"
    )


if __name__ == "__main__":
    asyncio.run(main())
