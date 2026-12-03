"""Phase 8 tests: the automation safety layer (classification + redaction)."""

from __future__ import annotations

import pytest

from core.automation import (
    FORBIDDEN_ACTIONS,
    classify_browser,
    classify_desktop,
    detect_sensitive_intent,
    ensure_action_allowed,
    is_forbidden,
    redact_params,
    sensitive_url,
)
from core.automation.errors import AutomationBlockedError


@pytest.mark.parametrize("action", sorted(FORBIDDEN_ACTIONS))
def test_forbidden_actions_are_blocked(action):
    assert is_forbidden(action)
    with pytest.raises(AutomationBlockedError):
        ensure_action_allowed(action)


def test_allowed_action_does_not_raise():
    ensure_action_allowed("navigate")


def test_read_only_browser_actions_are_safe():
    for action in ("get_text", "get_attribute", "count", "exists", "inspect", "errors"):
        assert classify_browser(action).risky is False


def test_navigating_to_payment_flow_is_risky():
    risk = classify_browser("navigate", {"url": "https://shop.com/checkout"})
    assert risk.risky
    assert risk.sensitive == "payment/auth flow"


def test_sensitive_intent_bumps_risk():
    risk = classify_browser("fill_form", {"fields": {"note": "please buy this now"}})
    assert risk.risky
    assert risk.sensitive == "buy"


def test_click_is_always_risky():
    assert classify_browser("click", {"selector": "#go"}).risky


def test_forbidden_browser_action_is_flagged():
    assert classify_browser("bypass_captcha").risky


def test_desktop_window_list_is_safe_but_activate_is_not():
    assert classify_desktop("windows", {"op": "list"}).risky is False
    assert classify_desktop("windows", {"op": "activate", "title": "x"}).risky


def test_desktop_screen_inspection_is_safe():
    assert classify_desktop("position").risky is False
    assert classify_desktop("size").risky is False
    assert classify_desktop("screenshot").risky


def test_sensitive_url_detection():
    assert sensitive_url("https://x.com/login") == "login"
    assert sensitive_url("https://example.com/about") is None


def test_detect_sensitive_intent_from_nested_params():
    assert detect_sensitive_intent({"fields": {"q": "send message"}}) == "send message"
    assert detect_sensitive_intent({"selector": "#ok"}) is None


def test_redact_params_masks_secrets_recursively():
    redacted = redact_params(
        {
            "username": "me",
            "password": "hunter2",
            "fields": {"card": "4111", "name": "me"},
        }
    )
    assert redacted["username"] == "me"
    assert redacted["password"] == "***redacted***"
    assert redacted["fields"]["card"] == "***redacted***"
    assert redacted["fields"]["name"] == "me"


def test_redact_params_empty():
    assert redact_params(None) == {}
