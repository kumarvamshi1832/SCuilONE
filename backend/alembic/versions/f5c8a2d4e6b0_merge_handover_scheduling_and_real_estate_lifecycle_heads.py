"""Merge the handover-scheduling, real-estate-lifecycle and customer-portal-lifecycle migration heads.

Revision ID: f5c8a2d4e6b0
Revises: c4d6e8f0a1b3, e4b9c2f7a108, ebea343c7d01
Create Date: 2026-11-22 00:00:00.000000

Pure merge: no schema operations. The three branches were audited and are independent of each other:

* c4d6e8f0a1b3 (parent b3c5d7e9f1a2) adds property_handovers.location / assigned_to / instructions / completion_remarks /
  cancellation_reason and re-creates ck_property_handovers_status.
* e4b9c2f7a108 (parent a8c5d7e9f1b3) adds the booking holds, the walk-in handover columns (handover_mode, contact_id, lead_id,
  customer_name, ... completed_by, ck_property_handovers_mode and four foreign keys) and rental_booking_requests. It does not touch
  ck_property_handovers_status or any column added by c4d6e8f0a1b3, so the two can be applied in either order.
* ebea343c7d01 is itself an empty merge of fa17c1a5e696 and d901_portal_lifecycle.

Every other revision that becomes reachable only through this merge is an empty (no-op) merge/stub revision, so on a database that
already contains the real schema changes, upgrading to this revision executes exactly one real migration (e4b9c2f7a108).
"""
from typing import Sequence, Union

revision: str = "f5c8a2d4e6b0"
down_revision: Union[str, Sequence[str], None] = ("c4d6e8f0a1b3", "e4b9c2f7a108", "ebea343c7d01")
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
