"""One-off repair: agency sale bookings that were confirmed from the generic Payments screen
before that screen knew about agency bookings.

Those bookings became Confirmed, but the agency confirmation side effects never ran:
  - the agency's booking request stayed "Approved"
  - the buyer was never added to the company's Contacts
  - the property stayed "Reserved" instead of "Booked"

This runs the same finishing step the agency confirmation uses
(app.services.agency_workflow.finalize_agency_sale_confirmation) for each such booking.

Usage (from backend/):
    venv/Scripts/python.exe scripts/repair_agency_confirmed_bookings.py           # dry run, changes nothing
    venv/Scripts/python.exe scripts/repair_agency_confirmed_bookings.py --apply   # make the changes
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env"))

from app.database.connection import SessionLocal  # noqa: E402
from app.models.agency_workflow import AgencySaleBookingRequest  # noqa: E402
from app.models.booking import Booking  # noqa: E402
from app.models.property import Property  # noqa: E402
from app.services.agency_workflow import finalize_agency_sale_confirmation  # noqa: E402


def main(apply: bool) -> int:
    db = SessionLocal()
    try:
        rows = (
            db.query(AgencySaleBookingRequest, Booking)
            .join(Booking, Booking.id == AgencySaleBookingRequest.booking_id)
            .filter(
                Booking.source_agency_id.isnot(None),
                Booking.status == "Confirmed",
                AgencySaleBookingRequest.status != "Confirmed",
            )
            .order_by(Booking.created_at)
            .all()
        )
        if not rows:
            print("Nothing to repair.")
            return 0

        for req, booking in rows:
            prop = db.query(Property).filter(Property.id == booking.property_id).first()
            print(
                f"booking {str(booking.id)[:8]}  {prop.name if prop else '?':<12} buyer {req.customer_name:<12} "
                f"request {req.status} -> Confirmed, property {prop.status if prop else '?'} -> Booked, contact add/link"
            )
            if apply:
                # Attribute the repair to whoever reviewed the request, falling back to the booking's creator.
                actor = req.company_reviewed_by or booking.created_by
                finalize_agency_sale_confirmation(db, booking.tenant_id, actor, req, booking)

        if apply:
            db.commit()
            print(f"Repaired {len(rows)} booking(s).")
        else:
            db.rollback()
            print(f"Dry run: {len(rows)} booking(s) would be repaired. Re-run with --apply to make the changes.")
        return 0
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main(apply="--apply" in sys.argv[1:]))
