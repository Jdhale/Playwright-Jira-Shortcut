"""Offer a matching saved workflow, then replay it through an observe-plan-act loop."""

import asyncio
import hashlib
import json
import pathlib
from playwright.async_api import TimeoutError as PlaywrightTimeoutError

from .actor import act, recorded_target_is_ready, use_current_tab_for_blank_link
from .cache import drop_plan, get_plan, make_key, put_plan, target_signature
from .observer import observe
from .planner import GeminiRateLimitError

KINDS = {"click": "click", "fill": "type", "select": "select", "check": "check",
         "uncheck": "uncheck", "file": "upload", "press_enter": "press_enter", "navigate": "navigate"}
SAFE_STEP_KEYS = ("kind", "label", "role", "url")


def _safe_step(step):
    """Return only the step fields that are safe to send to the planner; saved values stay local."""
    safe = {k: v for k, v in step.items() if k in SAFE_STEP_KEYS}
    safe["has_saved_value"] = step.get("value") is not None
    return safe


def _redact(message, step):
    """Remove saved form values from an error message before it is printed or sent to the planner."""
    sensitive = step.get("value") or []
    if not isinstance(sensitive, list):
        sensitive = [sensitive]
    for saved_value in sensitive:
        if saved_value:
            message = message.replace(str(saved_value), "[saved value]")
    return message


def _workflow_id(workflow):
    """Identify a workflow version using only its value-free name and action summary."""
    raw = json.dumps({"name": workflow.get("name"), "summary": workflow.get("summary", [])},
                     sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _cache_key(workflow, observation, phase, step_index=None):
    """Build a phase/step-specific key from workflow and observed page structure."""
    labels = [e.get("accessible_name") or e.get("aria_label") or e.get("text") or ""
              for e in observation.get("elements", [])]
    return make_key(_workflow_id(workflow), observation.get("url", ""),
                    observation.get("title", ""), labels, phase, step_index)


def _target_exists(plan, observation):
    """Check that a cached target still identifies the same observed control, not just an index."""
    target = plan.get("target_index")
    if target is None:
        return True
    item = next((e for e in observation["elements"] if e["index"] == target), None)
    signature = plan.get("target_signature")
    return item is not None and (signature is None or target_signature(item) == signature)


async def _get_plan(planner, workflow, index, step, expected, history, observation, error):
    """Return (plan, cache_key, from_cache), reusing a cached plan when the page and step still match."""
    key = _cache_key(workflow, observation, "act", index)
    if error is None:
        cached = get_plan(key)
        if cached and cached[0].get("action") == expected and _target_exists(cached[0], observation):
            return cached[0], key, True
        if cached:
            print("Discarding stale cached action plan; asking Gemini again.")
            drop_plan(key)
    plan = await asyncio.to_thread(planner.plan, "act", workflow["summary"], step,
                                  history[-8:], observation, error)
    return plan, key, False


async def _match(planner, workflow, state):
    """Ask whether this page matches the workflow, reusing a cached answer for the same page."""
    key = _cache_key(workflow, state, "match")
    cached = get_plan(key)
    if cached:
        print("Using cached workflow match.")
        match = cached[0]
        match.setdefault("reason", "cached planner result")
        return match
    first = workflow["actions"][0] if workflow["actions"] else {}
    current = {k: v for k, v in first.items() if k in SAFE_STEP_KEYS}
    match = await asyncio.to_thread(planner.plan, "match", workflow["summary"], current, [], state)
    put_plan(key, [match])
    print("Cached workflow match.")
    return match


async def replay(page, workflow, planner, max_steps):
    """Replay a user-approved learned workflow through the observe-plan-act loop."""
    active_page = page
    history, error, index = [], None, 0
    total = len(workflow["actions"])
    while index < total and len(history) < max_steps:
        step = workflow["actions"][index]
        safe_step = _safe_step(step)
        expected = KINDS.get(step["kind"])
        observation = await observe(active_page)
        try:
            plan, key, from_cache = await _get_plan(planner, workflow, index, safe_step, expected,
                                                    history, observation, error)
        except Exception as exc:
            print("Planning stopped gracefully: %s" % exc)
            break
        fallback_used = False
        if plan["action"] == "fail":
            if await recorded_target_is_ready(active_page, step):
                print("Planner could not identify a visible control; using the verified recorded selector.")
                plan = {"action": expected, "target_index": None, "reason": "verified recorded selector"}
                from_cache = False
                fallback_used = True
            else:
                print("Stopped: " + plan["reason"])
                break
        if plan["action"] == "done":
            break
        try:
            if plan["action"] != expected:
                raise ValueError("Planner action %r does not match learned action %r." % (plan["action"], expected))
            item = None
            if plan["target_index"] is not None:
                item = next(e for e in observation["elements"] if e["index"] == plan["target_index"])
            elif expected != "navigate" and not step.get("selector"):
                raise ValueError("No target_index was provided for this action.")
            opened_pages = []
            if expected == "click":
                reuse_tab = await use_current_tab_for_blank_link(
                    active_page, item, observation["elements"], step)
                if reuse_tab:
                    result = await act(active_page, expected, item, observation["elements"], step)
                else:
                    result = None
                    try:
                        async with active_page.expect_popup(timeout=1000) as popup_info:
                            result = await act(active_page, expected, item, observation["elements"], step)
                        opened_pages = [await popup_info.value]
                    except PlaywrightTimeoutError:
                        if result is None:
                            raise
            else:
                result = await act(active_page, expected, item, observation["elements"], step)
            if opened_pages:
                active_page = opened_pages[-1]
                try:
                    await active_page.wait_for_load_state("domcontentloaded", timeout=10000)
                except Exception:
                    pass
                print("A new browser tab opened; continuing the workflow there.")
            if not from_cache and not fallback_used:
                stored = dict(plan)
                if item is not None:
                    stored["target_signature"] = target_signature(item)
                put_plan(key, [stored])  # cache only after a successful action, without values/reason
            error = None
            history.append({"step": index + 1, "action": expected, "target": safe_step.get("label"), "result": result})
            source = " (cached)" if from_cache else ""
            print("%02d/%02d %-10s %s%s" % (index + 1, total, expected,
                                           safe_step.get("label") or safe_step.get("text") or "", source))
            index += 1
        except Exception as exc:
            if from_cache:
                drop_plan(key)  # a stale cached plan must not block the next attempt
            error = _redact(str(exc), step)
            history.append({"step": index + 1, "action": expected, "error": error})
            print("%02d/%02d failed: %s" % (index + 1, total, error))
    if index == total:
        print("Workflow completed.")
    elif len(history) >= max_steps:
        print("Stopped at the configured limit of %d steps." % max_steps)
    return active_page


async def watch(page, workflow, planner, max_steps, interval, headless=False):
    """Watch a live page and show an Automate button when the planner recognizes the workflow."""
    busy = asyncio.Event()

    async def on_automate(source, name):
        """Run the workflow only after the page's Automate button is clicked."""
        nonlocal page
        if name != workflow["name"] or busy.is_set():
            return "Already running or unknown workflow."
        busy.set()
        try:
            page = await replay(page, workflow, planner, max_steps)
            return "Workflow run finished."
        finally:
            busy.clear()

    await page.context.expose_binding("pyAutomate", on_automate)
    script = pathlib.Path(__file__).with_name("browser_button.js")
    await page.context.add_init_script(path=str(script))
    await page.add_script_tag(path=str(script))
    previous = None
    failure_delay = max(interval, 5)
    while True:
        if page.is_closed():
            print("Watcher stopped: browser closed.")
            return
        if not busy.is_set():
            try:
                state = await observe(page)
                fingerprint = json.dumps(state, sort_keys=True, ensure_ascii=False)
                if fingerprint != previous:
                    previous = fingerprint
                    match = await _match(planner, workflow, state)
                    failure_delay = max(interval, 5)
                    if match["action"] == "offer":
                        if headless:
                            print("Workflow recognized: " + match["reason"])
                            answer = await asyncio.to_thread(input, "Automate '%s'? [y/N] " % workflow["name"])
                            if answer.strip().lower() in ("y", "yes"):
                                busy.set()
                                try:
                                    page = await replay(page, workflow, planner, max_steps)
                                finally:
                                    busy.clear()
                        else:
                            await page.evaluate("name => window.__agentSetOffer && window.__agentSetOffer(name)",
                                                workflow["name"])
                            print("Workflow recognized. Click the page's Automate button to run it.")
                    else:
                        await page.evaluate("() => window.__agentSetOffer && window.__agentSetOffer(null)")
            except GeminiRateLimitError as exc:
                print("Watcher stopped: %s" % exc)
                return
            except asyncio.CancelledError:
                print("Watcher stopped.")
                return
            except Exception as exc:
                print("Page monitor: %s" % exc)
                previous = None
                try:
                    await asyncio.sleep(failure_delay)
                except asyncio.CancelledError:
                    print("Watcher stopped.")
                    return
                failure_delay = min(failure_delay * 2, 60)
                continue
        try:
            await asyncio.sleep(interval)
        except asyncio.CancelledError:
            print("Watcher stopped.")
            return
