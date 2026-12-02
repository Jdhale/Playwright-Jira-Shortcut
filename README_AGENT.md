# Learn and repeat browser workflows

The existing recorder captures a workflow once. This add-on saves its `steps.json` as a named workflow, then opens a browser and watches while you browse. When Gemini recognizes a similar page, an **Automate** button appears in the page. Clicking it approves replay of the recorded actions using an observe-plan-act loop. The browser is visible by default.

## Setup

Install the Python packages and Playwright browser:

```powershell
python -m pip install playwright google-genai
playwright install chromium
$env:GEMINI_API_KEY = "your Gemini API key"
```

## Record and learn

Record a workflow in the existing recorder, then use its output folder:

```powershell
python run.py https://example.com
python main.py learn recordings/<timestamp> --name contact-form
```

## Recognize and repeat

```powershell
python main.py watch workflows/contact-form.json
python main.py watch workflows/contact-form.json --url https://example.com --interval 4 --max-steps 30
```

The agent opens a headed browser on the recorded URL; you can navigate in that browser, and the agent asks Gemini to assess a page when its interactive snapshot changes. Clicking **Automate** approves replay. Close the browser to stop watching.

Add `--headless` to `watch` only if you want the approval prompt in the terminal instead of the page button.

The LLM sees visible element descriptions and workflow labels, but not saved field values or upload paths. Exact typed/selected values are retained in the local workflow JSON and reused during replay. During `learn`, provide a local path for each recorded file upload; the path is saved and reused. Protect the workflow file if it contains private data. Review the browser while the workflow runs; actions such as submitting a form can have real effects.

Validated planner decisions are cached in `workflows/plan_cache.json` for seven days. Cache keys ignore URL query values and include the workflow version, page title, visible control labels, and action phase/step. Only action/target metadata is stored; field values, upload paths, prompt text, and model reasoning are excluded. If a cached target changes or an action fails, the entry is discarded and Gemini is asked again. The cache is populated only after Gemini returns a valid plan, so a first request that fails with 503 cannot be served from an empty cache.

The initial replay supports clicks, text entry, selection, checkbox/radio toggles, file uploads, and Enter. It does not yet replay arbitrary drag/drop gestures, browser-history actions, or the recorder's blocked-action notes.

Set `GEMINI_MODEL` to override the default `gemini-flash-latest` model alias. The planner uses a small client interface in `agent/planner.py`, so another provider can be added later.
