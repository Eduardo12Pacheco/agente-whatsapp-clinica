"""Human approvals for high-risk tool calls (S20/S21/S22)."""

from __future__ import annotations

import builtins
from datetime import datetime

from clinic_whatsapp_agent.application.dto import Approval, HandleResult
from clinic_whatsapp_agent.application.ports import ApprovalRepository, Clock
from clinic_whatsapp_agent.application.services.conversation_service import (
    ConversationService,
)

__all__ = ["ApprovalsService"]


class ApprovalsService:
    """List, approve, reject and expire pending approvals, resuming the graph."""

    def __init__(
        self,
        approvals: ApprovalRepository,
        conversations: ConversationService,
        clock: Clock,
    ) -> None:
        self._approvals = approvals
        self._conversations = conversations
        self._clock = clock

    async def list(self, *, status: str | None = "pending") -> builtins.list[Approval]:
        """Return approvals sorted by expiry (pending by default)."""
        return await self._approvals.list(status=status)

    async def resolve(self, approval_id: str) -> Approval | None:
        """Return one approval row."""
        return await self._approvals.get(approval_id)

    async def approve(
        self, approval_id: str, *, decided_by: str, reason: str | None = None
    ) -> HandleResult:
        """Approve a pending call and resume the graph."""
        pending = await self._pending(approval_id)
        return await self._conversations.decide_approval(
            pending.id,
            approved=True,
            decided_by=decided_by,
            reason=reason,
        )

    async def reject(self, approval_id: str, *, decided_by: str, reason: str) -> HandleResult:
        """Reject a pending call; a reason is mandatory."""
        if not reason or not reason.strip():
            raise ValueError("a rejection reason is required")
        pending = await self._pending(approval_id)
        return await self._conversations.decide_approval(
            pending.id,
            approved=False,
            decided_by=decided_by,
            reason=reason.strip(),
        )

    async def expire_due(self, *, now: datetime | None = None) -> builtins.list[HandleResult]:
        """Expire pending approvals and resume each one with the apology path."""
        moment = now or self._clock.now()
        expired = await self._approvals.expire_due(moment)
        results: builtins.list[HandleResult] = []
        for approval in expired:
            results.append(
                await self._conversations.decide_approval(
                    approval.id,
                    approved=False,
                    decided_by="system",
                    expired=True,
                )
            )
        return results

    async def _pending(self, approval_id: str) -> Approval:
        approval = await self._approvals.get(approval_id)
        if approval is None:
            raise KeyError(approval_id)
        if approval.status != "pending":
            raise ValueError(f"approval {approval_id} is already {approval.status}")
        return approval
