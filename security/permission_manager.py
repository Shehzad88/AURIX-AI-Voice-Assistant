"""Central risk classification for actions that can affect other people or accounts."""

from __future__ import annotations

import re
from enum import IntEnum


class RiskLevel(IntEnum):
    LOW = 0
    MEDIUM = 1
    HIGH = 2


class PermissionManager:
    HIGH_RISK = re.compile(
        r"\b(send|publish|post|comment|like|unlike|repost|retweet|subscribe|unsubscribe|follow|unfollow|connect|invite|"
        r"delete|remove|buy|purchase|checkout|share|message|submit|place order|unfriend|block)\b",
        re.IGNORECASE,
    )

    @classmethod
    def classify(cls, action: str, description: str = "", *, post_form: bool = False) -> RiskLevel:
        if post_form or cls.HIGH_RISK.search(str(action) + " " + str(description)):
            return RiskLevel.HIGH
        if re.search(r"\b(create|move|rename|change|setting|upload)\b", str(action) + " " + str(description), re.I):
            return RiskLevel.MEDIUM
        return RiskLevel.LOW

    @classmethod
    def requires_confirmation(cls, action: str, description: str = "", *, post_form: bool = False) -> bool:
        return cls.classify(action, description, post_form=post_form) == RiskLevel.HIGH
