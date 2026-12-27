"""Opt-in synthetic browser checks against an isolated loopback app."""

import os
import socket
import threading
import time

import pytest
import uvicorn
from conftest import PASSWORD, PHONE, provision

from disasterops.config import Settings
from disasterops.main import create_app

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_BROWSER_TESTS") != "1",
    reason="Set RUN_BROWSER_TESTS=1 for Chromium checks",
)


@pytest.fixture(scope="module")
def chromium():
    playwright = pytest.importorskip("playwright.sync_api")
    with playwright.sync_playwright() as runtime:
        browser = runtime.chromium.launch()
        try:
            yield browser
        finally:
            browser.close()


@pytest.fixture
def browser_app(engine, chromium, request):
    provision(engine, "browser_dispatcher", "dispatcher")
    provision(engine, "browser_responder", "responder")
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        origin = f"http://127.0.0.1:{listener.getsockname()[1]}"
        settings = Settings(
            _env_file=None,
            server_public_url=origin,
            secure_cookies=False,
            emergency_sms_gateway_number=PHONE,
        )
        server = uvicorn.Server(
            uvicorn.Config(
                create_app(settings, engine),
                log_level="error",
                access_log=False,
                ws="none",
            )
        )
        thread = threading.Thread(
            target=server.run, kwargs={"sockets": [listener]}, daemon=True
        )
        thread.start()
        try:
            deadline = time.monotonic() + 5
            while (
                not server.started and time.monotonic() < deadline and thread.is_alive()
            ):
                time.sleep(0.02)
            assert server.started, "Loopback test app did not start"
            context = chromium.new_context(
                service_workers=getattr(request, "param", "block"), has_touch=True
            )
            context.route(
                "**/*",
                lambda route: (
                    route.continue_()
                    if route.request.url.startswith(origin + "/")
                    else route.abort()
                ),
            )
            page = context.new_page()
            page.set_default_timeout(5000)
            try:
                yield page, origin
            finally:
                context.close()
        finally:
            server.should_exit = True
            thread.join(timeout=10)
            assert not thread.is_alive(), "Loopback test app did not shut down"


def sign_up(page):
    page.get_by_role("button", name="Sign up", exact=True).click()
    dialog = page.get_by_role("dialog")
    dialog.get_by_label("Username").fill("browser_citizen")
    dialog.get_by_label("Password", exact=True).fill(PASSWORD)
    dialog.get_by_label("Confirm password").fill(PASSWORD)
    dialog.get_by_role("button", name="Create account").click()


def sign_in_operator(page, username):
    page.get_by_role("button", name="Operator sign in").click()
    dialog = page.get_by_role("dialog")
    dialog.get_by_label("Username").fill(username)
    dialog.get_by_label("Password").fill(PASSWORD)
    dialog.get_by_role("button", name="Sign in", exact=True).click()


@pytest.mark.parametrize("commit_point", ["before_reload", "never", "during_retry"])
def test_browser_recovers_sos_after_reload(browser_app, commit_point):
    from playwright.sync_api import expect

    page, origin = browser_app
    page.add_init_script("""
      navigator.geolocation.getCurrentPosition = (success, fail) => {
        if (sessionStorage.getItem('disasterops_pending_sos')) fail({code: 1});
        else success({coords: {latitude: 28.6, longitude: 77.2, accuracy: 8}});
      };
    """)
    page.goto(origin)
    sign_up(page)
    action = page.locator("#sosAction")
    notice = page.locator("#citizenNotice")
    browser_writes = []
    api_path = origin + "/api/v1/citizen/sos"

    def drop_first_response(route):
        browser_writes.append(route.request.post_data_json)
        if commit_point == "before_reload":
            assert route.fetch().status == 201
        route.abort()

    page.route(api_path, drop_first_response, times=1)
    action.click()
    expect(notice).to_contain_text("receipt is unconfirmed")
    saved = page.evaluate(
        "JSON.parse(sessionStorage.getItem('disasterops_pending_sos'))"
    )
    assert saved == {
        "request_id": browser_writes[0]["request_id"],
        "source": "BUTTON",
        "owner": "browser_citizen",
    }

    def observe_retry(route):
        browser_writes.append(route.request.post_data_json)
        if commit_point == "during_retry":
            assert route.fetch(post_data=browser_writes[0]).status == 201
        route.continue_()

    page.route(api_path, observe_retry)
    page.reload()
    expect(action).to_contain_text("Check or retry SOS")
    action.click()
    expect(notice).to_contain_text("SOS received by DisasterOps")
    assert page.evaluate("sessionStorage.getItem('disasterops_pending_sos')") is None
    expect(page.locator("#citizenReports article")).to_have_count(1)
    assert {write["request_id"] for write in browser_writes} == {saved["request_id"]}
    assert len(browser_writes) == (1 if commit_point == "before_reload" else 2)
    if commit_point == "never":
        expect(page.locator("#citizenReports")).to_contain_text("Location unavailable")


def test_mobile_controls_and_manual_assignment(browser_app):
    from playwright.sync_api import expect

    page, origin = browser_app
    page.add_init_script(
        "navigator.geolocation.getCurrentPosition = (_, fail) => fail({code: 1});"
    )
    page.set_viewport_size({"width": 320, "height": 760})
    page.goto(origin)

    def check_mobile_widths():
        for width in [320, 375, 390]:
            page.set_viewport_size({"width": width, "height": 760})
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")

    check_mobile_widths()
    opener = page.get_by_role("button", name="Citizen sign in")
    assert opener.bounding_box()["height"] >= 44
    opener.tap()
    dialog = page.get_by_role("dialog")
    expect(dialog.get_by_label("Username")).to_be_focused()
    page.keyboard.press("Escape")
    expect(dialog).to_have_count(0)
    expect(opener).to_be_focused()

    sign_up(page)
    expect(page.locator("#citizenHeading")).to_be_focused()
    check_mobile_widths()
    page.locator("#tabBtnHospital").click()
    expect(page.locator("#tabContentHospital")).to_contain_text("Synthetic examples")
    page.locator("#tabBtnSos").click()
    page.get_by_role("button", name="Prepare SOS by SMS").tap()
    expect(page.locator("#smsNotice")).to_contain_text("without a GPS fix")
    expect(page.locator("#smsNotice")).to_contain_text("yet to acknowledge")
    expect(page.locator("#smsLink")).to_have_attribute(
        "href", f"sms:{PHONE}?body=DISASTEROPS%20SOS"
    )
    page.keyboard.press("Escape")
    page.locator("#sosAction").click()
    expect(page.locator("#citizenNotice")).to_contain_text("SOS received")
    page.get_by_role("button", name="I am safe").click()
    expect(page.locator("#statusTitle")).to_have_text("I am safe")
    expect(page.locator("#citizenReports article")).to_have_count(1)
    page.locator("#profileButton").click()
    page.get_by_role("button", name="Sign out").click()

    sign_in_operator(page, "browser_dispatcher")
    expect(page.locator("#workQueueTitle")).to_have_text("SOS review queue")
    check_mobile_widths()
    page.set_viewport_size({"width": 1440, "height": 900})
    expect(page.locator("#rescueLeafletMap")).to_contain_text("Map unavailable")
    page.get_by_role("button", name="Open incident").click()
    page.get_by_label("Responder username").fill("browser_responder")
    page.get_by_role("button", name="Assign", exact=True).click()
    expect(page.locator("#workQueue")).to_contain_text(
        "awaiting responder confirmation"
    )
    page.get_by_role("button", name="Sign out").click()

    sign_in_operator(page, "browser_responder")
    expect(page.locator("#workQueueTitle")).to_have_text("My assignments")
    page.get_by_role("button", name="Confirm assignment").click()
    expect(page.locator("#workQueue")).to_contain_text("Assignment confirmed")


@pytest.mark.parametrize("browser_app", ["allow"], indirect=True)
def test_offline_shell_prepares_only_an_sms_draft(browser_app):
    from playwright.sync_api import expect

    page, origin = browser_app
    page.add_init_script(
        "navigator.geolocation.getCurrentPosition = (_, fail) => fail({code: 1});"
    )
    page.goto(origin)
    assert page.evaluate(
        """async number => {
      const deadline = performance.now() + 5000;
      while (performance.now() < deadline) {
        if (navigator.serviceWorker.controller && localStorage.getItem('disasterops_gateway_number') === number) return true;
        await new Promise(resolve => setTimeout(resolve, 25));
      }
      return false;
    }""",
        PHONE,
    ), "Service worker and project gateway config did not become ready"
    page.context.set_offline(True)
    page.reload()
    page.get_by_role("button", name="Prepare SOS by SMS").click()
    expect(page.locator("#smsNotice")).to_contain_text(
        "SMS draft ready without a GPS fix"
    )
    expect(page.locator("#smsNotice")).to_contain_text("yet to acknowledge")
    paths = page.evaluate("""async () => {
      const cache = await caches.open((await caches.keys()).find(key => key.startsWith('disasterops-')));
      return (await cache.keys()).map(request => new URL(request.url).pathname).sort();
    }""")
    assert paths == ["/", "/app.js", "/styles.css"]
