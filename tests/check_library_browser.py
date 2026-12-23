"""Run against Vite on port 5173: uv run --with playwright python tests/check_library_browser.py."""

import asyncio
from urllib.parse import parse_qs, urlparse

from playwright.async_api import Page, Route, async_playwright, expect
from twitch_spy.media_downloader.constants import CONTENT_MODE


HARNESS = """
import React from '/node_modules/.vite/deps/react.js';
import JobList from '/src/components/JobList.tsx';
import JobOverview from '/src/components/JobOverview.tsx';
const handlers = new Map();
window.selections = [];
window.toggles = 0;
window.testSocket = {
    connected: true,
    sent: [],
    on(name, handler) {
        if (!handlers.has(name)) handlers.set(name, new Set());
        handlers.get(name).add(handler);
    },
    off(name, handler) { handlers.get(name)?.delete(handler); },
    emit(name) { this.sent.push(name); },
    receive(name, data) { handlers.get(name)?.forEach(fn => fn(data)); },
};
export default function App() {
    const [currentTrackUrl, setCurrentTrackUrl] = React.useState();
    return React.createElement(React.Fragment, null,
        React.createElement(JobOverview, {socket: window.testSocket}),
        React.createElement(JobList, {
            socket: window.testSocket,
            currentTrackUrl,
            onMusicSelected: job => {
                window.selections.push(job.id);
                setCurrentTrackUrl(job.url);
            },
            onTogglePlayback: async () => ++window.toggles % 2 ? "pause" : "play",
        })
    );
}
"""


def track(index: int) -> dict[str, object]:
    return {
        "id": str(index), "url": f"https://youtube.com/watch?v={index}",
        "content_name": f"Track {index:04d}", "status": "finished",
        "content_type": CONTENT_MODE.AUDIO.value, "platform": "YOUTUBE", "single_item": True,
        "url_valid": True, "download_dir": "music",
        "thumbnail_url": f"/jobs/{index}/thumbnail",
    }


def sortable_track(index: int) -> dict[str, object]:
    return {
        **track(index),
        "duration_seconds": 1700 - index if index != 1 else None,
        "added_at": 1_700_000_000 + index if index != 1 else None,
    }


async def check_keyboard(page: Page) -> None:
    search = page.get_by_role("textbox", name="Search tracks")
    cards = page.locator('[class*="gridContainer"] > [role="button"]')
    press = page.keyboard.press
    sort = page.get_by_role("combobox", name="Sort")
    await sort.press("/")
    await expect(sort).to_be_focused()
    await sort.blur()
    await press("/")
    await expect(search).to_be_focused()
    await press("/")
    await expect(search).to_have_value("/")
    await search.fill("missing song")
    await press("ArrowDown")
    await expect(search).to_be_focused()
    await press("Escape")
    await expect(search).to_have_value("")
    await press("Tab")
    await expect(cards.first).to_be_focused()
    await press("Tab")
    await expect(page.get_by_role("button", name="Show more tracks")).to_be_focused()
    await press("Shift+Tab")
    await expect(cards.first).to_be_focused()
    await press("ArrowLeft")
    await press("Control+ArrowRight")
    await expect(cards.first).to_be_focused()
    await press("ArrowDown")
    await expect(cards.nth(4)).to_be_focused()
    await page.set_viewport_size({"width": 920, "height": 768})
    await press("ArrowDown")
    await expect(cards.nth(7)).to_be_focused()
    await cards.nth(47).focus()
    await press("ArrowRight")
    await expect(cards.nth(47)).to_be_focused()
    await press("ArrowDown")
    await expect(cards).to_have_count(96)
    await expect(cards.nth(50)).to_be_focused()
    await expect(cards.nth(50)).to_be_in_viewport(ratio=0.99)
    assert await page.evaluate("window.selections") == ["47"]
    await press("Enter")
    await cards.nth(50).dispatch_event("keydown", {"key": "Enter", "repeat": True})
    await press("Control+Enter")
    assert await page.evaluate("window.selections") == ["47", "1571"]
    card = cards.nth(50)
    await page.keyboard.down("Enter")
    await page.keyboard.down("Enter")
    await page.keyboard.up("Enter")
    await expect(card).to_be_focused()
    assert await page.evaluate("window.toggles") == 1
    await expect(card.locator("[data-playback-cue]")).to_have_count(0)
    await page.emulate_media(reduced_motion="reduce")
    await card.evaluate("""card => {
        window.icons = [];
        card.addEventListener("animationstart", event => {
            const cue = event.target;
            if (!cue.dataset.playbackCue) return;
            const frames = cue.getAnimations()[0].effect.getKeyframes();
            window.icons.push([cue.dataset.playbackCue, frames.every(frame =>
                !frame.transform && frame.opacity === "1")]);
        });
    }""")
    await press("Enter")
    await page.wait_for_function("window.icons.length === 2")
    await expect(card.locator("[data-playback-cue]")).to_have_count(0)
    assert await page.evaluate("window.icons") == [["pause", True], ["play", True]]
    await page.emulate_media(reduced_motion="no-preference")
    await expect(card).to_be_focused()
    await page.set_viewport_size({"width": 1366, "height": 768})
    await press("/")
    await page.keyboard.type("Track 000")
    await expect(cards).to_have_count(10)
    await press("ArrowDown")
    await press("ArrowRight")
    await press("ArrowRight")
    await press("ArrowDown")
    await press("ArrowDown")
    await expect(cards.nth(6)).to_be_focused()
    await press("ArrowLeft")
    await press("ArrowUp")
    await press("ArrowUp")
    await expect(search).to_be_focused()
    await press("ArrowDown")
    await press("/")
    await page.keyboard.type("replacement")
    await expect(search).to_have_value("replacement")
    await press("Escape")


async def main() -> None:
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(headless=True, channel="msedge")
        page = await browser.new_page(viewport={"width": 1366, "height": 768})
        errors: list[str] = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        await page.route("**/src/App.tsx*", lambda route: route.fulfill(
            content_type="application/javascript", body=HARNESS,
        ))
        artwork: list[str] = []

        async def thumbnail(route: Route) -> None:
            artwork.append(route.request.url)
            await route.fulfill(status=204)

        await page.route("**/jobs/*/thumbnail", thumbnail)
        held: list[Route] = []
        hold_pages = True
        fail_pages = False

        async def fulfill_page(route: Route) -> None:
            offset = int(parse_qs(urlparse(route.request.url).query)["offset"][0])
            end = min(offset + 48, 1622)
            await route.fulfill(json={
                "jobs": [sortable_track(index) for index in range(offset, end)],
                "total": 1622, "next_offset": end if end < 1622 else None,
            })

        async def library(route: Route) -> None:
            if hold_pages:
                held.append(route)
            elif fail_pages:
                await route.fulfill(status=503)
            else:
                await fulfill_page(route)

        await page.route("**/library?*", library)

        async def next_request() -> Route:
            for _ in range(100):
                if held:
                    return held.pop(0)
                await page.wait_for_timeout(20)
            raise AssertionError("No library request arrived")

        await page.goto("http://127.0.0.1:5173")
        sort = page.get_by_role("combobox", name="Sort")
        card_titles = page.locator('[class*="gridContainer"] h3')
        await expect(sort).to_have_value("newest")
        await expect(page.get_by_text("Loading your first tracks…")).to_be_visible()
        await expect(page.locator('[class*="skeletonCard"]')).to_have_count(6)
        # StrictMode aborts the first mount's request; fulfill all initial requests.
        await page.wait_for_timeout(200)
        for route in list(held):
            await fulfill_page(route)
            held.remove(route)
        await expect(card_titles.first).to_have_text("Track 0047")
        await expect(page.locator('[role="button"]')).to_have_count(48)
        second = await next_request()
        await expect(page.get_by_role("status")).to_contain_text("48 of 1622")
        await page.get_by_role("button", name="Track Finished Track 0047", exact=False).click()
        assert await page.evaluate("window.selections") == ["47"]
        assert len(artwork) < 48, len(artwork)

        # A live change must win over later pages, including the final snapshot.
        updated = {**sortable_track(0), "content_name": "Live title", "status": "failed"}
        await page.evaluate("job => testSocket.receive('atom_update_status', job)", updated)
        await expect(page.get_by_role("heading", name="Track 0000", exact=True)).to_have_count(0)
        await page.get_by_role("textbox", name="Search tracks").fill("Track 1621")
        await expect(page.get_by_text("Looking for matching tracks…")).to_be_visible()
        hold_pages = False
        await fulfill_page(second)
        await expect(page.get_by_role("heading", name="Track 1621", exact=True)).to_be_visible(timeout=15000)
        await expect(page.get_by_role("status")).to_have_count(0)
        await page.get_by_role("textbox", name="Search tracks").fill("")
        await expect(page.locator('[role="button"]')).to_have_count(48)
        await check_keyboard(page)
        await page.get_by_role("button", name="Show more tracks").click()
        await expect(page.locator('[role="button"]')).to_have_count(96)
        await expect(card_titles.first).to_have_text("Track 1621")
        for value, first in [("shortest", 1621), ("longest", 2), ("newest", 1621), ("oldest", 2)]:
            await sort.select_option(value)
            await expect(card_titles.first).to_have_text(f"Track {first:04d}")
            await expect(card_titles).to_have_count(48)
        await page.get_by_role("textbox", name="Search tracks").fill("Track 000")
        for value in ("shortest", "longest", "newest", "oldest"):
            await sort.select_option(value)
            await expect(card_titles.last).to_have_text("Track 0001")
        await page.get_by_role("textbox", name="Search tracks").fill("")
        await sort.select_option("library")
        await page.locator("#statusFilter").select_option("failed")
        await expect(page.get_by_role("heading", name="Live title", exact=True)).to_be_visible()
        await page.get_by_role("textbox", name="Search tracks").press("ArrowDown")
        await page.keyboard.press("Enter")
        await page.keyboard.press("Tab")
        await expect(page.locator("summary")).to_be_focused()
        await page.keyboard.press("Enter")
        await expect(page.locator("details")).to_have_attribute("open", "")
        await page.keyboard.press("Tab")
        retry = page.get_by_role("button", name="Retry download", exact=True)
        await expect(retry).to_be_focused()
        await page.route("**/jobs/0/retry", lambda route: route.fulfill(status=204))
        async with page.expect_request("**/jobs/0/retry") as request:
            await page.keyboard.press("Enter")
        assert (await request.value).method == "POST"
        assert await page.evaluate("window.selections") == ["47", "1571"]
        assert await page.evaluate("window.toggles") == 2

        # Reconnection retains cards, partial failures remain actionable, retry recovers.
        await page.locator("#statusFilter").select_option("finished")
        hold_pages = True
        await page.evaluate("testSocket.receive('connect')")
        await expect(page.locator('[role="button"]')).to_have_count(48)
        first = await next_request()
        hold_pages = False
        fail_pages = True
        await fulfill_page(first)
        await expect(page.get_by_role("alert")).to_be_visible()
        await expect(page.locator('[role="button"]')).to_have_count(48)
        fail_pages = False
        await page.get_by_role("button", name="Retry loading").click()
        await expect(page.get_by_role("alert")).to_have_count(0)
        await expect(page.get_by_role("status")).to_have_count(0, timeout=15000)
        assert "request_initial_data" not in await page.evaluate("testSocket.sent")
        assert "request_statistics" in await page.evaluate("testSocket.sent")

        # An empty first page during startup must keep polling until scanning completes.
        hold_pages = True
        await page.reload()
        await page.wait_for_timeout(200)
        for route in list(held):
            await route.fulfill(json={
                "jobs": [], "total": 0, "next_offset": None,
                "scan": {"state": "loading", "processed": 0, "error": None},
            })
            held.remove(route)
        await expect(page.get_by_role("status")).to_contain_text("Preparing your library in the background")
        await expect(page.get_by_text("Nothing here just yet")).to_have_count(0)
        pending = await next_request()
        await pending.fulfill(json={
            "jobs": [track(0)], "total": 1, "next_offset": None,
            "scan": {"state": "loading", "processed": 1, "error": None},
        })
        await expect(page.get_by_role("heading", name="Track 0000", exact=True)).to_be_visible()
        await page.screenshot(path="dist/library-background-preview.png")
        pending = await next_request()
        assert "offset=1" in pending.request.url
        await pending.fulfill(json={
            "jobs": [track(1)], "total": 2, "next_offset": None,
            "scan": {"state": "complete", "processed": 2, "error": None},
        })
        await expect(page.get_by_role("heading", name="Track 0001", exact=True)).to_be_visible()
        await expect(page.get_by_role("status")).to_have_count(0)
        await expect(page.locator('[role="button"]')).to_have_count(2)
        await page.screenshot(path="dist/library-progressive-preview.png")
        # Switch tracks before the first triangle can finish fading.
        await page.add_style_tag(content="[data-playback-cue] { animation-play-state: paused; }")
        cards = page.locator("[data-library-card]")
        await cards.first.click()
        await expect(cards.first.locator('[data-playback-cue="play"]')).to_be_visible()
        await cards.last.press("Enter")
        await expect(cards.last.locator('[data-playback-cue="play"]')).to_be_visible()
        await expect(page.locator("[data-playback-cue]")).to_have_count(1)
        assert not errors, errors
        await browser.close()
        print("Passed: 1622 tracks, progressive rendering, lazy artwork, keyboard navigation, "
              "search, sorting, live updates, show more, reconnect and retry")


if __name__ == "__main__":
    asyncio.run(main())
