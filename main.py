"""Learn recorded workflows and replay them later with Gemini and Playwright."""

import argparse
import asyncio
import json
import pathlib

from playwright.async_api import async_playwright

from agent.loop import watch
from agent.planner import GeminiClient, Planner
from recorder_app.session import launch_chrome


def learn(recording, name, output):
    """Convert a recorder steps.json into a local reusable workflow file."""
    if pathlib.Path(name).name != name or name in ("", ".", ".."):
        raise ValueError("Workflow name must be a simple file name without a path.")
    data = json.loads((recording / "steps.json").read_text(encoding="utf-8"))
    actions = []
    for step in data["steps"]:
        if step.get("kind") not in {"click", "fill", "select", "check", "uncheck", "file", "press_enter"}:
            continue
        candidates = step.get("candidates") or []
        best = step.get("best") or (candidates[0] if candidates else {})
        selector = best.get("css")
        value = step.get("value")
        if step["kind"] == "file":
            paths = input("Enter local path(s) for uploaded file %s (separate multiple paths with ;): " % (value or "")).strip()
            value = [p.strip() for p in paths.split(";") if p.strip()]
            if not value or not all(pathlib.Path(p).is_file() for p in value):
                raise ValueError("Each upload path must name an existing local file.")
            value = value[0] if len(value) == 1 else value
        actions.append({"kind": step["kind"], "label": step.get("label"), "role": step.get("role"),
                        "text": step.get("text"), "value": value, "url": step.get("url"),
                        "selector": selector})
    if not actions:
        raise ValueError("The recording contains no supported actions.")
    summary = [{k: item[k] for k in ("kind", "label", "role", "url") if item.get(k) is not None}
               for item in actions]
    workflow = {"name": name, "url": data["url"], "summary": summary, "actions": actions}
    output.mkdir(parents=True, exist_ok=True)
    path = output / (name + ".json")
    path.write_text(json.dumps(workflow, indent=2, ensure_ascii=False), encoding="utf-8")
    print("Learned %d actions into %s" % (len(actions), path.resolve()))
    print("Exact field values are stored in this local JSON file and are not sent to Gemini.")


async def run_watch(workflow_path, url, headless, max_steps, interval):
    """Open a Playwright browser and watch for a learned workflow match."""
    if max_steps < 1 or interval < 1:
        raise ValueError("--max-steps and --interval must be positive.")
    workflow = json.loads(workflow_path.read_text(encoding="utf-8"))
    planner = Planner(GeminiClient())
    async with async_playwright() as playwright:
        browser = await launch_chrome(playwright, headless=headless)
        try:
            page = await (await browser.new_context()).new_page()
            await page.goto(url or workflow["url"], wait_until="domcontentloaded")
            print("Watching this browser page. Close the browser to stop.")
            await watch(page, workflow, planner, max_steps, interval, headless=headless)
        finally:
            await browser.close()


def main():
    """Parse learn/replay commands and dispatch to the appropriate workflow action."""
    parser = argparse.ArgumentParser(description="Learn and repeat browser workflows.")
    commands = parser.add_subparsers(dest="command", required=True)
    learn_cmd = commands.add_parser("learn", help="create a workflow from a recorder output folder")
    learn_cmd.add_argument("recording", type=pathlib.Path, help="folder containing steps.json")
    learn_cmd.add_argument("--name", required=True, help="workflow name")
    learn_cmd.add_argument("--out", type=pathlib.Path, default=pathlib.Path("workflows"))
    watch_cmd = commands.add_parser("watch", help="watch while you browse and show an Automate button on a match")
    watch_cmd.add_argument("workflow", type=pathlib.Path)
    watch_cmd.add_argument("--url", help="starting page (defaults to the learned URL)")
    watch_cmd.add_argument("--headless", action="store_true", help="hide the browser; headed by default")
    watch_cmd.add_argument("--max-steps", type=int, default=30)
    watch_cmd.add_argument("--interval", type=int, default=4, help="seconds between page checks")
    args = parser.parse_args()
    try:
        if args.command == "learn":
            learn(args.recording, args.name, args.out)
        else:
            asyncio.run(run_watch(args.workflow, args.url, args.headless, args.max_steps, args.interval))
    except Exception as exc:
        print("Agent stopped: %s" % exc)
        return 1
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        print("\nWatcher stopped by user.")
