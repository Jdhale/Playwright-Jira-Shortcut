"""Turn approved workflow actions and planner-selected element indexes into Playwright calls."""

import json


def _attribute_selector(tag, name, value):
    """Build a quoted, visible CSS selector for a stable element attribute."""
    return tag + "[" + name + "=" + json.dumps(value) + "]:visible"


async def _locator(page, item, observed):
    """Build a preferred locator and disambiguate it using the observed element index."""
    tag, index = item["tag"], item["index"]
    candidates = []
    if item.get("testid"):
        same = [e for e in observed if e["tag"] == tag and e.get("testid") == item["testid"]]
        candidates.append((page.locator(_attribute_selector(tag, "data-testid", item["testid"])), same.index(item)))
    if item.get("id"):
        same = [e for e in observed if e["tag"] == tag and e.get("id") == item["id"]]
        candidates.append((page.locator(_attribute_selector(tag, "id", item["id"])), same.index(item)))
    name = item.get("accessible_name") or item.get("aria_label") or item.get("text")
    role = item.get("role")
    if role and name:
        same = [e for e in observed if e.get("role") == role and
                (e.get("accessible_name") or e.get("aria_label") or e.get("text")) == name]
        if same:
            candidates.append((page.get_by_role(role, name=name, exact=True), same.index(item)))
    if item.get("placeholder"):
        same = [e for e in observed if e["tag"] == tag and e.get("placeholder") == item["placeholder"]]
        candidates.append((page.locator(_attribute_selector(tag, "placeholder", item["placeholder"])), same.index(item)))
    if item.get("text"):
        same = [e for e in observed if e.get("tag") == tag and e.get("text") == item["text"]]
        if same:
            candidates.append((page.get_by_text(item["text"], exact=True), same.index(item)))
    for locator, nth in candidates:
        if await locator.count() > nth:
            return locator.nth(nth)
    raise LookupError("No stable locator remains for observed element %d (%s)." % (index, name or tag))


async def recorded_target_is_ready(page, step):
    """Check that a saved selector identifies a usable control or visible CodeMirror editor."""
    selector = step.get("selector")
    if not selector:
        return False
    try:
        target = page.locator(selector).first
        if await target.count() == 0 or not await target.is_enabled():
            return False
        if await target.is_visible():
            return True
        editor = await _codemirror_host(page, target)
        return editor is not None and await editor.is_visible()
    except Exception:
        return False


async def _codemirror_host(page, target):
    """Return the visible CodeMirror editor containing a hidden textarea, if present."""
    index = await target.evaluate("""el => {
      const editor = el.closest('.CodeMirror');
      return editor ? Array.from(document.querySelectorAll('.CodeMirror')).indexOf(editor) : -1;
    }""")
    return page.locator(".CodeMirror").nth(index) if index >= 0 else None


async def _fill_target(page, target, value):
    """Fill a normal input directly or type through CodeMirror's visible editor surface."""
    if await target.is_visible():
        await target.fill(value)
        return
    editor = await _codemirror_host(page, target)
    if editor is None or not await editor.is_visible():
        await target.fill(value)
        return
    await editor.click()
    await editor.press("Control+A")
    await page.keyboard.insert_text(value)


async def use_current_tab_for_blank_link(page, item, observed, step):
    """Keep replay on the editor page by retargeting a recorded new-tab link to this tab."""
    selector = step.get("selector")
    if selector:
        target = page.locator(selector).first
    elif item is not None:
        target = await _locator(page, item, observed)
    else:
        return False
    return await target.evaluate("""el => {
      if (el.tagName.toLowerCase() !== 'a' || (el.getAttribute('target') || '').toLowerCase() !== '_blank') return false;
      el.setAttribute('target', '_self');
      return true;
    }""")


async def act(page, action, item, observed, step):
    """Execute one learned step; typed and selected values come from the local workflow file."""
    if action == "navigate":
        await page.goto(step["url"])
        target = None
    else:
        selector = step.get("selector")
        if selector:
            target = page.locator(selector)
            if await target.count() == 0:
                raise LookupError("Recorded selector no longer matches an element: %s" % selector)
            target = target.first
        elif item is None:
            raise LookupError("The planner did not select a target element.")
        else:
            target = await _locator(page, item, observed)
        if action == "click":
            await target.click()
        elif action == "type":
            await _fill_target(page, target, step.get("value") or "")
        elif action == "select":
            await target.select_option(label=(step.get("value") or "").split(", "))
        elif action == "check":
            await target.check()
        elif action == "uncheck":
            await target.uncheck()
        elif action == "upload":
            await target.set_input_files(step.get("value"))
        elif action == "press_enter":
            await target.press("Enter")
        else:
            raise ValueError("Unsupported learned action: " + action)
    try:
        await page.wait_for_load_state("networkidle", timeout=5000)
    except Exception:
        await page.wait_for_timeout(350)
    return "completed"
