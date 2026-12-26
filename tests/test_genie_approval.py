from datetime import datetime, timedelta, timezone

import pytest

from app.genie.approval import ApprovalStage, PendingApproval, advance_approval


def pending(total=500):
    now = datetime.now(timezone.utc)
    return PendingApproval("confirmation-secret", now + timedelta(minutes=5), total, 4), now


def test_approval_requires_direct_yes_and_exact_cart_version():
    preview, now = pending()
    assert advance_approval(preview, "yes, add another", 4, now) is None
    assert advance_approval(preview, "yes", 5, now) is None
    assert advance_approval(preview, "yes", 4, now) == ApprovalStage.READY
    assert advance_approval(preview, "yes", 4, now) is None


def test_high_value_needs_two_separate_confirmations():
    preview, now = pending(total=2001)
    assert advance_approval(preview, "yes", 4, now) == ApprovalStage.HIGH_VALUE
    assert advance_approval(preview, "yes", 4, now) == ApprovalStage.READY


def test_approval_expires_and_rejects_naive_timestamps():
    preview, now = pending()
    assert advance_approval(preview, "yes", 4, now + timedelta(minutes=5)) is None
    with pytest.raises(ValueError):
        PendingApproval("secret", datetime.now(), 500, 4)