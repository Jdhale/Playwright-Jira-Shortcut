from playwright.sync_api import sync_playwright, expect


def run():
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=False)
        page = browser.new_page()
        page.on("dialog", lambda dialog: dialog.accept())

        # Step 1: Open the website: https://www.w3schools.com/html/html_form_elements.asp
        page.goto("https://www.w3schools.com/html/html_form_elements.asp")
        # Step 2: Click the "Example" element
        page.locator("div.w3-example:nth-of-type(4) > h3").click()
        # NOTE: GET /user-sync returned 400
        # NOTE: request GET /d/sync/cookie/generic failed (net::ERR_TOO_MANY_REDIRECTS)
        # Step 3: Click the "HTML Input Types" link
        page.locator("a.overview_header:nth-of-type(51)").click()
        # Step 4: The page changed to: https://www.w3schools.com/html/html_form_input_types.asp
        # (this happened by itself, nothing to do)
        # Step 5: Click the "Input Type Password" element
        page.get_by_text("Input Type Password", exact=True).click()
        # Step 6: Click the "HTML Input Attributes" link
        page.get_by_role("link", name="HTML Input Attributes", exact=True).click()
        # NOTE: request GET /sid/json failed (net::ERR_CONNECTION_TIMED_OUT)
        # Step 7: The page changed to: https://www.w3schools.com/html/html_form_attributes.asp
        # (this happened by itself, nothing to do)
        # Step 8: Click the "Try it Yourself »" link
        page.locator("div.w3-example:nth-of-type(4) > a.w3-btn.w3-margin-bottom").click()
        # NOTE: request GET /sid/json failed (net::ERR_CONNECTION_TIMED_OUT)
        # NOTE: request GET /syncframe failed (net::ERR_CONNECTION_TIMED_OUT)
        # Step 9: Type "janhvi" in an unnamed field
        page.locator("div.CodeMirror.cm-s-default > div:nth-of-type(1) > textarea").fill("janhvi")
        # Step 10: Click an unnamed element
        page.locator("div.CodeMirror-scroll:nth-of-type(6)").click()
        # Step 11: Clear an unnamed field
        page.locator("div.CodeMirror.cm-s-default > div:nth-of-type(1) > textarea").fill("")
        # Step 12: Click the "Run ❯" button
        page.locator("#runbtn").click()

        page.wait_for_timeout(2000)
        browser.close()


if __name__ == "__main__":
    run()
