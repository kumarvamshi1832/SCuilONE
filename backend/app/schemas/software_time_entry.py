from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


class ManualTimeEntryCreate(BaseModel):
    activity_id: UUID | None = None
    project_task_id: UUID | None = None
    duration_minutes: int = Field(gt=0, le=1440)
    work_date: date | None = None
    notes: str | None = Field(default=None, max_length=2000)
    is_billable: bool = False

    @model_validator(mode="after")
    def require_target(self):
        if self.activity_id is None and self.project_task_id is None:
            raise ValueError("Provide either project_task_id or activity_id")
        return self


class TimerStartRequest(BaseModel):
    activity_id: UUID | None = None
    project_task_id: UUID | None = None
    notes: str | None = Field(default=None, max_length=2000)
    is_billable: bool = False

    @model_validator(mode="after")
    def require_target(self):
        if self.activity_id is None and self.project_task_id is None:
            raise ValueError("Provide either project_task_id or activity_id")
        return self


class SoftwareTimeEntryUpdate(BaseModel):
    duration_minutes: int | None = Field(default=None, gt=0, le=1440)
    work_date: date | None = None
    notes: str | None = Field(default=None, max_length=2000)
    is_billable: bool | None = None


class SoftwareTimeEntryResponse(BaseModel):
    id: UUID
    tenant_id: UUID
    activity_id: UUID | None = None
    project_task_id: UUID | None = None
    user_id: UUID
    duration_minutes: int | None
    work_date: date
    notes: str | None
    is_billable: bool
    billing_status: Literal["Unreviewed", "Approved", "Rejected", "Invoiced"]
    invoice_id: UUID | None = None
    source: Literal["manual", "timer"]
    started_at: datetime | None
    stopped_at: datetime | None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)
