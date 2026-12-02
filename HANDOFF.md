# Short handoff for the next model

## Goal and current behavior

This project records browser workflows, saves them as local JSON, then watches a Playwright browser and offers an **Automate** button when Gemini recognizes a similar page. Clicking the button runs the saved steps through an observe-plan-act loop. Exact form values and upload paths stay in the local workflow JSON and are omitted from Gemini prompts.

Plain-English task triggering is future scope. The current flow is learn once, then watch and repeat.

## Main files

- `run.py`, `recorder_app/`: original workflow recorder; outputs `recordings/<timestamp>/steps.json`.
- `main.py`: `learn` and `watch` CLI commands.
- `agent/observer.py`: visible controls, URL, and title; no raw HTML.
- `agent/planner.py`: Gemini client, JSON validation, model config, and retries.
- `agent/actor.py`: locator selection and Playwright actions.
- `agent/loop.py`: page watcher, Automate button connection, replay, errors, and backoff.
- `agent/cache.py`: seven-day JSON cache for validated action/target plans.
- `agent/browser_button.js`: injects the page button and calls the Python `pyAutomate` binding.
- `README_AGENT.md`: setup and usage. `workflows/` has learned workflow JSON files.

## Current failure / where to look

The watcher starts, but Gemini calls fail in `agent/planner.py` at `client.models.generate_content` with `503 UNAVAILABLE` (“model currently experiencing high demand”). The call propagates through `Planner.plan`; `agent/loop.py:watch` logs it and retries with increasing delays up to 60 seconds. This 503 is provider capacity, not a bad key.

An earlier run also reached `429 RESOURCE_EXHAUSTED`: the error reported the free-tier daily request limit for `gemini-3.8-flash` (20/day). Gemini quotas are project-level, so another key in the same project does not reset that limit. The current code stops the watcher on 429. Check AI Studio's rate-limit page or wait for reset before retrying.

To try a different available model, set `GEMINI_MODEL` before launching, e.g. in PowerShell: `$env:GEMINI_MODEL = "gemini-3.6-flash"`. Availability and quota vary by project/model. Avoid leaving the watcher retrying a persistent 503; stop with Ctrl+C.

## Done and remaining

- Implemented workflow learning, continuous page monitoring, approval button, click/type/select/check/upload/Enter replay, JSON validation/retry, 503 backoff, 429 stop, and Ctrl+C handling.
- Planner cache uses a workflow-version/page/phase/step key, excludes query values and form/upload values, expires after seven days, and evicts stale targets or failed cached actions.
- Offline Automate-button + type/click replay passed in installed Chrome with a mock planner. CLI and learning smoke checks passed.
- **Important cache limit:** it is seeded only by successful valid Gemini responses (match result immediately; action result after successful replay). If all Gemini calls are returning 503, there is no plan to cache yet; the watcher must wait or use a working model once to seed it.
- **Still needed:** successful live Gemini recognition/replay and a cache hit across two real watch runs after API capacity/quota is available. Do not claim the real Gemini loop is verified yet.
- `main.py learn` now preserves each recorded best CSS selector in the workflow. `agent/actor.py` uses that recorded selector first, allowing unnamed/CodeMirror fields and controls such as `#runbtn` to replay without Gemini having to rediscover them. Re-learn older workflows from their `recordings/<timestamp>` folder to add these selectors.
- Tester check passed locally with Playwright Chromium: the recorded CodeMirror-style textarea selector filled exact `Janhvi</h1>` and the `#runbtn` click handler ran. A learning smoke check confirmed both selectors are saved. This used a local mock page, not a live W3Schools/Gemini end-to-end run.
- If Gemini returns `fail` for a replay action, `agent/loop.py` now falls back only when the recorded selector matches an enabled, visible control or a hidden CodeMirror textarea inside a visible editor. `agent/actor.py` clicks the CodeMirror surface, selects existing text, and inserts the saved value through its focused textarea. For recorded links with `target="_blank"`, replay retargets the link to the current tab so later steps continue on the editor page. The fallback action is not cached. Local Playwright checks verified the link navigation, replacement of existing editor text, and following `#runbtn` click.
- Check `agent/planner.py`, `agent/loop.py`, and `main.py` first for further runtime failures.

## Unrelated existing issues / maintenance

- `check_locators.py` imports missing `recorder_app.health_check`; root `health_check.py` also has package-relative imports.
- Root-level recorder modules duplicate but diverge from `recorder_app/`. Do not consolidate them without asking the user.
- Do not overwrite the recorder entry point; `run.py` remains the recorder and `main.py` remains the agent.
