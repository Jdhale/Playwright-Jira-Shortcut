"""
writers.py - writes the result files from the list of recorded steps.

    steps_for_jira.txt   numbered plain-text steps (paste into Jira)
    locators.txt         the best locator for every step (short and simple)
    test_playwright.py   runnable Playwright script
    steps.json           machine-readable copy of the steps
"""

import base64
import html
import json
import pathlib
import shutil

from .locator_code import indent_block, playwright_action, playwright_locator, selenium_display

RAW_DIR = "_raw_screenshots"


def finished(steps):
    """Only steps that are completely filled in."""
    return [s for s in steps if s.get("ready")]


def render_jira(steps, url, started, shot_names=None):
    """Plain numbered steps with any failures and exported screenshot paths."""
    shot_names = shot_names or {}
    lines = ["Steps performed", "Website: %s" % url,
             "Recorded on: %s" % started.strftime("%Y-%m-%d %H:%M"), ""]
    for number, step in enumerate(finished(steps), 1):
        lines.append("%d. %s" % (number, step["text"]))
        for problem in step["failures"]:
            lines.append("   Problem: %s" % problem)
        if step.get("id") in shot_names:
            lines.append("   Screenshot: %s" % shot_names[step["id"]])
    return "\n".join(lines) + "\n"


def render_locators(steps):
    """Only what you need: the step, the Playwright locator and the Selenium locator."""
    out = ["BEST LOCATOR FOR EACH STEP", ""]
    for number, step in enumerate(finished(steps), 1):
        best = step.get("best")
        if not best:
            continue  # steps like "open website" have no element
        out.append("%d. %s" % (number, step["text"]))
        out.append("   Playwright : %s" % playwright_locator(step["frames"], best))
        selenium = selenium_display(step).split("\n")
        if len(selenium) == 1:
            out.append("   Selenium   : %s" % selenium[0])
        else:
            out.append("   Selenium   :")
            out.append(indent_block("\n".join(selenium), 15))
        if best["count"] != 1:
            out.append("   Warning    : matches %s elements, not exactly one" % best["count"])
        out.append("")
    return "\n".join(out)


def render_playwright(steps):
    """A runnable Playwright (Python) script that repeats all recorded steps."""
    lines = ["from playwright.sync_api import sync_playwright, expect", "", "",
             "def run():", "    with sync_playwright() as p:",
             '        browser = p.chromium.launch(channel="chrome", headless=False)',
             "        page = browser.new_page()",
             '        page.on("dialog", lambda dialog: dialog.accept())', ""]
    for number, step in enumerate(finished(steps), 1):
        lines.append("        # Step %d: %s" % (number, step["text"]))
        lines.append(indent_block(playwright_action(step), 8))
        for problem in step["failures"]:
            lines.append("        # NOTE: %s" % problem)
    lines += ["", "        page.wait_for_timeout(2000)", "        browser.close()", "", "",
              'if __name__ == "__main__":', "    run()", ""]
    return "\n".join(lines)


def render_report_html(steps, url, started, out_dir, shot_names):
    """Create one HTML report with embedded screenshots."""
    items = []
    for step in finished(steps):
        parts = ["<li><p class='t'>%s</p>" % html.escape(step["text"])]
        for problem in step["failures"]:
            parts.append("<p class='p'>Problem: %s</p>" % html.escape(problem))
        shot = shot_names.get(step.get("id"))
        if shot:
            data = base64.b64encode((pathlib.Path(out_dir) / shot).read_bytes()).decode("ascii")
            parts.append("<img src='data:image/png;base64,%s'>" % data)
        parts.append("</li>")
        items.append("".join(parts))
    style = ("body{font-family:Arial,sans-serif;max-width:900px;margin:24px auto;padding:0 12px}"
             "li{margin-bottom:28px}.t{font-weight:600;margin:0 0 6px}.p{color:#b91c1c;margin:2px 0}"
             "img{max-width:100%;border:1px solid #ccc;border-radius:4px;margin-top:6px}")
    return ("<!doctype html><meta charset='utf-8'><title>Steps performed</title><style>%s</style>"
            "<h2>Steps performed</h2><p>Website: %s<br>Recorded on: %s</p><ol>%s</ol>"
            % (style, html.escape(url), started.strftime("%Y-%m-%d %H:%M"), "".join(items)))


def export_screenshots(out_dir, steps):
    """Copy raw screenshots into a numbered screenshots folder."""
    out_dir = pathlib.Path(out_dir)
    target = out_dir / "screenshots"
    target.mkdir(exist_ok=True)
    for old in target.glob("step_*.png"):
        old.unlink()
    names = {}
    for number, step in enumerate(finished(steps), 1):
        raw = out_dir / RAW_DIR / (step.get("shot") or "")
        if step.get("shot") and raw.exists():
            name = "step_%02d.png" % number
            shutil.copyfile(raw, target / name)
            names[step["id"]] = "screenshots/" + name
    return names


def save_json(out_dir, steps, url, started):
    """Write a machine-readable copy of the recorded steps."""
    data = {"url": url, "started": started.isoformat(), "steps": finished(steps)}
    (pathlib.Path(out_dir) / "steps.json").write_text(
        json.dumps(data, indent=2, ensure_ascii=False, default=str), encoding="utf-8")


def save_all(out_dir, steps, url, started):
    """Write the live result files after each step."""
    out_dir = pathlib.Path(out_dir)
    (out_dir / "steps_for_jira.txt").write_text(render_jira(steps, url, started), encoding="utf-8")
    (out_dir / "locators.txt").write_text(render_locators(steps), encoding="utf-8")
    (out_dir / "test_playwright.py").write_text(render_playwright(steps), encoding="utf-8")
    save_json(out_dir, steps, url, started)


def export_final(out_dir, steps, url, started):
    """Write final text, screenshots, and an HTML report after review."""
    out_dir = pathlib.Path(out_dir)
    shot_names = export_screenshots(out_dir, steps)
    save_all(out_dir, steps, url, started)
    (out_dir / "steps_for_jira.txt").write_text(
        render_jira(steps, url, started, shot_names), encoding="utf-8")
    if shot_names:
        (out_dir / "report.html").write_text(
            render_report_html(steps, url, started, out_dir, shot_names), encoding="utf-8")
    shutil.rmtree(out_dir / RAW_DIR, ignore_errors=True)
