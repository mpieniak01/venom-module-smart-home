from __future__ import annotations

from dataclasses import dataclass

ALLOW_KEYWORDS: tuple[str, ...] = (
    "light",
    "lights",
    "scene",
    "vacuum",
    "purifier",
    "lamp",
    "clean",
)
HIGH_RISK_KEYWORDS: tuple[str, ...] = (
    "door",
    "garage",
    "alarm",
    "camera",
    "lock",
)


@dataclass(frozen=True)
class PolicyDecision:
    allowed: bool
    normalized_intent: str
    requires_confirmation: bool
    reason: str | None


class PolicyEngine:
    def __init__(self, require_confirm_for_high_risk: bool) -> None:
        self._require_confirm_for_high_risk = require_confirm_for_high_risk

    def evaluate(self, text: str, confirm: bool) -> PolicyDecision:
        normalized = " ".join(text.strip().lower().split())
        if not normalized:
            return PolicyDecision(
                allowed=False,
                normalized_intent="",
                requires_confirmation=False,
                reason="empty command",
            )

        if any(token in normalized for token in HIGH_RISK_KEYWORDS):
            if self._require_confirm_for_high_risk and not confirm:
                return PolicyDecision(
                    allowed=True,
                    normalized_intent=normalized,
                    requires_confirmation=True,
                    reason="high-risk command requires confirmation",
                )
            return PolicyDecision(
                allowed=False,
                normalized_intent=normalized,
                requires_confirmation=False,
                reason="high-risk command blocked by default",
            )

        if not any(token in normalized for token in ALLOW_KEYWORDS):
            return PolicyDecision(
                allowed=False,
                normalized_intent=normalized,
                requires_confirmation=False,
                reason="command category not allowlisted",
            )

        return PolicyDecision(
            allowed=True,
            normalized_intent=normalized,
            requires_confirmation=False,
            reason=None,
        )

