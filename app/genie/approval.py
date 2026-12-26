from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum


class ApprovalStage(str, Enum):
    PREVIEW = "preview"
    HIGH_VALUE = "high_value"
    READY = "ready"


@dataclass
class PendingApproval:
    confirmation_id: str
    expires_at: datetime
    total: int
    cart_version: int
    stage: ApprovalStage = ApprovalStage.PREVIEW

    def __post_init__(self) -> None:
        if self.expires_at.tzinfo is None:
            raise ValueError("Confirmation expiry must include a timezone")


def explicitly_confirms(message: str) -> bool:
    return message.strip().casefold() in {"yes", "yes.", "yes!"}


def advance_approval(
    pending: PendingApproval,
    message: str,
    cart_version: int,
    now: datetime | None = None,
) -> ApprovalStage | None:
    current_time = now or datetime.now(timezone.utc)
    if current_time.tzinfo is None:
        raise ValueError("Current time must include a timezone")
    if current_time >= pending.expires_at or cart_version != pending.cart_version:
        return None
    if not explicitly_confirms(message):
        return None
    if pending.stage == ApprovalStage.PREVIEW and pending.total > 2000:
        pending.stage = ApprovalStage.HIGH_VALUE
    elif pending.stage in {ApprovalStage.PREVIEW, ApprovalStage.HIGH_VALUE}:
        pending.stage = ApprovalStage.READY
    else:
        return None
    return pending.stage