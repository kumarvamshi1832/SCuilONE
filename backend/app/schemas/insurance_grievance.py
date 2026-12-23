"""Pydantic v2 schemas for cross-vertical Insurance Grievances & Customer Appeals."""
from __future__ import annotations

from datetime import date, datetime
from typing import Generic, Literal, TypeVar
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

T = TypeVar("T")

GrievanceVertical = Literal["health", "term_life", "personal_accident", "motor", "travel", "general"]
GrievanceCategory = Literal[
    "policy_issuance_delay",
    "premium_dispute",
    "payment_dispute",
    "claim_rejection",
    "claim_settlement_delay",
    "incorrect_policy_details",
    "agent_misconduct",
    "customer_service",
    "refund_delay",
    "other",
]
GrievanceSource = Literal["walk_in", "portal", "email", "phone"]
GrievanceStatus = Literal[
    "submitted",
    "acknowledged",
    "assigned",
    "under_review",
    "information_requested",
    "resolved",
    "rejected",
    "escalated",
    "closed",
]


class InsGrievanceCreate(BaseModel):
    customer_id: UUID | None = None  # ignored on portal routes (derived from session)
    vertical: GrievanceVertical = "general"
    policy_id: UUID | None = None
    claim_id: UUID | None = None
    category: GrievanceCategory
    description: str = Field(..., min_length=5, max_length=4000)
    source: GrievanceSource = "walk_in"
    documents: list[dict] = Field(default_factory=list)
    target_resolution_date: date | None = None


class InsGrievanceAssignRequest(BaseModel):
    assigned_officer_id: UUID


class InsGrievanceTransitionRequest(BaseModel):
    status: Literal["acknowledged", "under_review", "information_requested", "escalated"]
    escalation_reason: str | None = None


class InsGrievanceResolveRequest(BaseModel):
    decision: Literal["resolved", "rejected"]
    resolution_notes: str | None = None


class InsGrievanceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tenant_id: UUID
    complaint_number: str
    customer_id: UUID
    vertical: str
    policy_id: UUID | None
    claim_id: UUID | None
    category: str
    description: str
    source: str
    documents: list
    assigned_officer_id: UUID | None
    escalation_level: int
    escalation_reason: str | None
    target_resolution_date: date
    status: str
    resolution_notes: str | None
    resolved_at: datetime | None
    closed_at: datetime | None
    created_at: datetime
    updated_at: datetime


class InsGrievancePaginatedResponse(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    page_size: int
    pages: int
