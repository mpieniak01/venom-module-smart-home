from venom_module_google_home.services.policy import PolicyEngine


def test_policy_allows_basic_allowlisted_command() -> None:
    policy = PolicyEngine(require_confirm_for_high_risk=True)
    decision = policy.evaluate("turn off light in living room", confirm=False)
    assert decision.allowed is True
    assert decision.requires_confirmation is False


def test_policy_requires_confirmation_for_high_risk() -> None:
    policy = PolicyEngine(require_confirm_for_high_risk=True)
    decision = policy.evaluate("open garage door", confirm=False)
    assert decision.allowed is True
    assert decision.requires_confirmation is True


def test_policy_blocks_unknown_category() -> None:
    policy = PolicyEngine(require_confirm_for_high_risk=True)
    decision = policy.evaluate("buy groceries", confirm=False)
    assert decision.allowed is False
    assert decision.reason == "command category not allowlisted"

