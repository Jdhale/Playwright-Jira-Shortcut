"""
health_check.py - LOCATOR HEALTH CHECK.

Replays a saved recording (steps.json) in a browser and, for every step, checks whether the
recorded locator still finds EXACTLY ONE element. It then performs the action so the next page
loads, exactly like the original run. Results are printed and saved to health_report.txt.

  OK          the locator matches exactly 1 element
  BROKEN      it matches 0 elements   (a working backup locator is suggested when one exists)
  NOT UNIQUE  it matches 2 or more elements
"""

import asyncio
import json
import pathlib

from playwright.async_api import async_playwright

from .recorder_app.locator_code import cand_shown
from .recorder_app.session import launch_chrome

ACTIONS = ("click", "fill", "select", "check", "uncheck", "press_enter")


def build_locator(page, frames, cand):
    """Playwright Locator for a candidate (inside iframes if needed). Uses CSS, or XPath for text locators."""
    scope = page
    for frame in frames:
        scope = scope.frame_locator(frame["css"])
    return scope.locator(cand["css"] if cand["css"] else "xpath=" + cand["xpath"])


async def wait_count(locator, seconds=4.0):
    """How many elements the locator matches; waits up to `seconds` for the page to show it."""
    waited = 0.0
    while True:
        try:
            count = await locator.count()
        except Exception:
            count = 0
        if count > 0 or waited >= seconds:
            return count
        await asyncio.sleep(0.25)
        waited += 0.25


async def perform(step, locator):
    """Repeat the recorded action so the website moves on to the next state."""
    kind, value = step["kind"], step.get("value") or ""
    if kind == "click":
        await locator.click(timeout=5000)
    elif kind == "fill":
        await locator.fill(value, timeout=5000)
    elif kind == "select":
        await locator.select_option(label=value.split(", "), timeout=5000)
    elif kind == "check":
        await locator.check(timeout=5000)
    elif kind == "uncheck":
        await locator.uncheck(timeout=5000)
    elif kind == "press_enter":
        await locator.press("Enter", timeout=5000)


async def check_step(page, step):
    """Check one step. Returns (status, message lines, locator to use for the action or None)."""
    best = step["best"]
    locator = build_locator(page, step["frames"], best)
    count = await wait_count(locator)
    if count == 1:
        return "OK", ["the locator matches exactly 1 element"], locator

    fix, fix_locator = None, None
    for cand in step["candidates"][1:]:           # look for a backup that works
        backup = build_locator(page, step["frames"], cand)
        if await backup.count() == 1:
            fix, fix_locator = cand, backup
            break

    status = "BROKEN" if count == 0 else "NOT UNIQUE"
    lines = ["%s matches %d element(s)" % (cand_shown(best), count)]
    if fix:
        lines.append("FIX: use %s (%s) instead - it matches exactly 1 element" % (cand_shown(fix), fix["name"]))
    use = locator if count == 1 else (fix_locator or (locator.first if count > 1 else None))
    return status, lines, use


async def check_recording(folder, show=False):
    """Replay a recording folder and report locator health. Returns the counts as a dict."""
    folder = pathlib.Path(folder)
    data = json.loads((folder / "steps.json").read_text(encoding="utf-8"))
    counts = {"OK": 0, "BROKEN": 0, "NOT UNIQUE": 0, "ACTION FAILED": 0}
    report = ["LOCATOR HEALTH CHECK", "Recording: %s" % folder, "Website  : %s" % data["url"], ""]

    async with async_playwright() as playwright:
        browser = await launch_chrome(playwright, headless=not show)
        page = await (await browser.new_context()).new_page()
        page.on("dialog", lambda dialog: asyncio.ensure_future(dialog.accept()))

        for number, step in enumerate(data["steps"], 1):
            if step["kind"] == "open":
                await page.goto(step["url"])
                continue
            if not step.get("best"):
                continue                      # steps without an element (page changed, popup, note)

            status, lines, locator = await check_step(page, step)
            counts[status] += 1
            report.append("Step %d: %s" % (number, step["text"]))
            report.append("   %-10s %s" % (status, lines[0]))
            report.extend("   %-10s %s" % ("", extra) for extra in lines[1:])

            if step["kind"] in ACTIONS and locator is not None:
                try:
                    await perform(step, locator)
                    await page.wait_for_timeout(500)
                except Exception as exc:
                    counts["ACTION FAILED"] += 1
                    report.append("   %-10s could not repeat the action: %s" % ("ACTION", str(exc).splitlines()[0]))
        await browser.close()

    report += ["", "SUMMARY: %d OK, %d broken, %d not unique, %d action(s) failed" % (
        counts["OK"], counts["BROKEN"], counts["NOT UNIQUE"], counts["ACTION FAILED"])]
    text = "\n".join(report) + "\n"
    (folder / "health_report.txt").write_text(text, encoding="utf-8")
    print(text)
    return counts
