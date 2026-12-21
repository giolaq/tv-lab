"""Use a running demo to test the actual web controls."""
from playwright.sync_api import sync_playwright, expect

with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page()
    page.goto("http://127.0.0.1:8765/")
    expect(page.locator("#mode")).to_contain_text("LOCAL DEMO")
    expect(page.locator("#upload")).to_be_disabled()
    page.keyboard.press("F1")
    expect(page.locator("#log")).to_have_text("Tidal")
    page.get_by_role("button", name="right", exact=True).click()
    expect(page.locator("#log")).to_have_text("Highland")
    page.keyboard.press("ArrowLeft")
    expect(page.locator("#log")).to_have_text("Tidal")
    with page.expect_download() as dl:
        page.locator("#save").click()
    assert dl.value.path().read_bytes().startswith(b"\xff\xd8")
    assert page.request.get("http://127.0.0.1:8765/frame").status == 403
    assert page.request.post("http://127.0.0.1:8765/key", headers={
        "Origin": "https://example.com", "X-TV-Lab": "1"}, data="right").status == 403
    page.set_viewport_size({"width": 360, "height": 800})
    assert page.evaluate("document.body.scrollWidth <= innerWidth")
    browser.close()
    print("Browser checks passed")
