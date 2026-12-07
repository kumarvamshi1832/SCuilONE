
from datetime import datetime, timezone
from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
from sqlalchemy import func

from app.core.dependencies import require_active_user
from app.core.permissions import require_permission
from app.database.connection import SessionLocal
from app.models.booking import Booking
from app.models.customer_booking_journey import CustomerBookingRequest
from app.models.payment import Payment
from app.models.payment_refund import PaymentRefund
from app.models.payment_plan import PaymentPlan, PaymentPlanInstallment
from app.schemas.payment import (
    PaymentCreate,
    PaymentDecision,
    PaymentResponse,
)
from app.services.audit_service import log_audit
from app.services.payment_allocation import (
    IN_FLIGHT_STATUSES,
    PAYMENT_STATUSES,
    installment_position,
    sync_installment_status,
)
from app.services.customer_portal_notifications import notify_booking_customer
from app.core.timeutils import utcnow_naive


router = APIRouter(prefix="/api/v1/bookings/{booking_id}/payments", tags=["Booking Payments"])


def format_inr(amount: Decimal) -> str:
    """Format an amount the way the UI shows it, with Indian digit grouping: ₹5,00,000 / ₹12,50,000.50."""
    value = Decimal(str(amount)).quantize(Decimal("0.01"))
    sign = "-" if value < 0 else ""
    whole, _, paise = f"{abs(value):.2f}".partition(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        whole = ",".join(groups) + "," + tail
    return f"{sign}₹{whole}" + ("" if paise == "00" else f".{paise}")


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def get_tenant_and_user(current_user: dict):
    try:
        return UUID(str(current_user["tenant_id"])), UUID(str(current_user["user_id"]))
    except (KeyError, TypeError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authenticated user context.",
        )


def get_booking(
    db: Session,
    booking_id: UUID,
    tenant_id: UUID,
    lock: bool = False,
):
    query = db.query(Booking).filter(
        Booking.id == booking_id,
        Booking.tenant_id == tenant_id,
    )
    if lock:
        query = query.with_for_update()

    booking = query.first()
    if not booking:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Booking not found.",
        )
    return booking


def get_payment(
    db: Session,
    payment_id: UUID,
    booking_id: UUID,
    tenant_id: UUID,
    lock: bool = False,
):
    query = db.query(Payment).filter(
        Payment.id == payment_id,
        Payment.booking_id == booking_id,
        Payment.tenant_id == tenant_id,
    )
    if lock:
        query = query.with_for_update()

    payment = query.first()
    if not payment:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Payment not found.",
        )
    return payment


def payment_snapshot(payment: Payment) -> dict:
    return {
        "id": payment.id,
        "booking_id": payment.booking_id,
        "installment_id": payment.installment_id,
        "amount": payment.amount,
        "payment_method": payment.payment_method,
        "transaction_reference": payment.transaction_reference,
        "status": payment.status,
        "payment_date": payment.payment_date,
        "verified_by": payment.verified_by,
        "verified_at": payment.verified_at,
        "notes": payment.notes,
    }


def audit_payment(
    db: Session,
    tenant_id: UUID,
    user_id: UUID,
    action: str,
    payment: Payment,
    description: str,
    before_data=None,
):
    log_audit(
        db=db,
        tenant_id=tenant_id,
        user_id=user_id,
        action=action,
        module="payments",
        record_id=payment.id,
        description=description,
        before_data=before_data,
        after_data=payment_snapshot(payment),
    )


@router.post(
    "/",
    response_model=PaymentResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_payment(
    booking_id: UUID,
    payload: PaymentCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
    _permission=Depends(require_permission("booking.payment.create")),
):
    tenant_id, user_id = get_tenant_and_user(current_user)

    try:
        booking = get_booking(db, booking_id, tenant_id, lock=True)

        if booking.status not in ("Pending", "Confirmed"):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Payments can only be recorded for active bookings.",
            )

        active_plan = db.query(PaymentPlan).filter(
            PaymentPlan.tenant_id == tenant_id,
            PaymentPlan.booking_id == booking.id,
            PaymentPlan.status == "Active",
        ).first()
        if active_plan and payload.installment_id is None:
            raise HTTPException(
                status_code=422,
                detail="Select the instalment this payment is for because this booking has an active payment plan.",
            )

        installment = None
        if payload.installment_id is not None:
            installment = (
                db.query(PaymentPlanInstallment)
                .join(PaymentPlan, PaymentPlan.id == PaymentPlanInstallment.payment_plan_id)
                .filter(
                    PaymentPlanInstallment.id == payload.installment_id,
                    PaymentPlanInstallment.tenant_id == tenant_id,
                    PaymentPlan.booking_id == booking.id,
                    PaymentPlan.tenant_id == tenant_id,
                    PaymentPlan.status == "Active",
                )
                .first()
            )
            if not installment:
                raise HTTPException(status_code=404, detail="Active payment-plan instalment not found for this booking.")
            booking_payments = db.query(Payment).filter(Payment.tenant_id == tenant_id, Payment.booking_id == booking.id).all()
            booking_refunds = db.query(PaymentRefund).filter(PaymentRefund.tenant_id == tenant_id, PaymentRefund.booking_id == booking.id, PaymentRefund.status == "Processed").all()
            position = installment_position(installment, booking_payments, booking_refunds)
            if payload.amount > position["payable"]:
                raise HTTPException(
                    409,
                    f"Payment exceeds this instalment's payable balance of {position['payable']:.2f} "
                    f"(outstanding {position['outstanding']:.2f}, already awaiting verification {position['pending']:.2f}).",
                )

        payment_cap = Decimal(str(booking.booking_amount if booking.status == "Pending" else booking.agreed_price))
        prior_payments = db.query(Payment).filter(Payment.tenant_id == tenant_id, Payment.booking_id == booking.id, Payment.status.in_(("Verified", *IN_FLIGHT_STATUSES))).all()
        pending_or_verified = sum((Decimal(str(item.amount)) for item in prior_payments), Decimal("0.00"))
        processed_refunds = db.query(PaymentRefund).filter(PaymentRefund.tenant_id == tenant_id, PaymentRefund.booking_id == booking.id, PaymentRefund.status == "Processed").all()
        refunded_total = sum((Decimal(str(item.amount)) for item in processed_refunds), Decimal("0.00"))
        available = max(Decimal("0.00"), payment_cap - pending_or_verified + refunded_total)
        if payload.amount > available:
            raise HTTPException(409, f"Payment exceeds the current payable balance of {available:.2f}.")
        if payload.transaction_reference and payload.transaction_reference.strip():
            duplicate_reference = db.query(Payment.id).filter(Payment.tenant_id == tenant_id, func.lower(Payment.transaction_reference) == payload.transaction_reference.strip().lower()).first()
            if duplicate_reference:
                raise HTTPException(409, "This transaction reference has already been recorded for another payment.")

        payment_date = payload.payment_date or utcnow_naive()

        payment = Payment(
            tenant_id=tenant_id,
            booking_id=booking.id,
            installment_id=installment.id if installment else None,
            amount=payload.amount,
            payment_method=payload.payment_method,
            transaction_reference=(
                payload.transaction_reference.strip()
                if payload.transaction_reference
                else None
            ),
            status="Pending",
            payment_date=payment_date,
            verified_by=None,
            verified_at=None,
            notes=payload.notes,
            created_by=user_id,
        )

        db.add(payment)
        db.flush()

        audit_payment(
            db,
            tenant_id,
            user_id,
            "CREATE",
            payment,
            f"Recorded payment of {payment.amount} for booking {booking.id}; awaiting verification.",
        )

        db.commit()
        db.refresh(payment)
        return payment

    except HTTPException:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise


@router.get("/", response_model=list[PaymentResponse])
def list_payments(
    booking_id: UUID,
    payment_status: str | None = Query(default=None, alias="status"),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
    _permission=Depends(require_permission("booking.payment.view")),
):
    tenant_id, _ = get_tenant_and_user(current_user)
    get_booking(db, booking_id, tenant_id)

    query = db.query(Payment).filter(
        Payment.tenant_id == tenant_id,
        Payment.booking_id == booking_id,
    )

    if payment_status:
        if payment_status not in PAYMENT_STATUSES:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid payment status filter.",
            )
        query = query.filter(Payment.status == payment_status)

    return (
        query.order_by(Payment.payment_date.desc(), Payment.created_at.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )


@router.get("/{payment_id}", response_model=PaymentResponse)
def get_payment_details(
    booking_id: UUID,
    payment_id: UUID,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
    _permission=Depends(require_permission("booking.payment.view")),
):
    tenant_id, _ = get_tenant_and_user(current_user)
    get_booking(db, booking_id, tenant_id)
    return get_payment(db, payment_id, booking_id, tenant_id)


@router.post("/{payment_id}/decision", response_model=PaymentResponse)
def decide_payment(
    booking_id: UUID,
    payment_id: UUID,
    payload: PaymentDecision,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_active_user),
    _permission=Depends(require_permission("booking.payment.verify")),
):
    tenant_id, user_id = get_tenant_and_user(current_user)

    try:
        booking = get_booking(db, booking_id, tenant_id, lock=True)
        payment = get_payment(
            db, payment_id, booking_id, tenant_id, lock=True
        )

        if payment.status not in IN_FLIGHT_STATUSES:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Only pending or under-verification payments can be decided.",
            )
        if payload.status == "Under Verification" and payment.status == "Under Verification":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This payment is already under verification.",
            )


        if payload.status == "Verified":
            if booking.status not in ("Pending", "Confirmed"):
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Payments for inactive bookings cannot be verified.",
                )

            verified_payments = (
                db.query(Payment)
                .filter(
                    Payment.tenant_id == tenant_id,
                    Payment.booking_id == booking.id,
                    Payment.status == "Verified",
                )
                .all()
            )

            processed_refunds = (
                db.query(PaymentRefund)
                .filter(
                    PaymentRefund.tenant_id == tenant_id,
                    PaymentRefund.booking_id == booking.id,
                    PaymentRefund.status == "Processed",
                )
                .all()
            )

            total_received = sum(
                (Decimal(str(item.amount)) for item in verified_payments),
                Decimal("0.00"),
            )

            total_refunded = sum(
                (Decimal(str(item.amount)) for item in processed_refunds),
                Decimal("0.00"),
            )

            net_received = total_received - total_refunded

            # Only money already verified (net of processed refunds) counts against the cap.
            # Other payments still awaiting a decision are not counted: each of them is checked
            # here again when it is verified, so over-collection is still impossible, and one
            # duplicate or mistaken submission can no longer block verifying the genuine payment.
            is_pending_booking = booking.status == "Pending"
            payment_cap = Decimal(str(booking.booking_amount if is_pending_booking else booking.agreed_price))
            payment_amount = Decimal(str(payment.amount))
            if net_received + payment_amount > payment_cap:
                room = max(Decimal("0.00"), payment_cap - net_received)
                limit_text = (
                    f"Until the booking is confirmed it can only take the token of {format_inr(payment_cap)}"
                    if is_pending_booking
                    else f"The agreed price is {format_inr(payment_cap)}"
                )
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=(
                        f"Can't verify {format_inr(payment_amount)}. {limit_text}, "
                        f"{format_inr(net_received)} is already verified, so at most {format_inr(room)} more can be verified. "
                        "Reject this payment, or ask for a corrected amount."
                    ),
                )

            if payment.installment_id is not None:
                installment = (
                    db.query(PaymentPlanInstallment)
                    .join(PaymentPlan, PaymentPlan.id == PaymentPlanInstallment.payment_plan_id)
                    .filter(
                        PaymentPlanInstallment.id == payment.installment_id,
                        PaymentPlanInstallment.tenant_id == tenant_id,
                        PaymentPlan.booking_id == booking.id,
                        PaymentPlan.tenant_id == tenant_id,
                        PaymentPlan.status == "Active",
                    )
                    .with_for_update()
                    .first()
                )
                if not installment:
                    raise HTTPException(status_code=409, detail="The linked instalment is no longer active.")

                linked_verified = db.query(Payment).filter(
                    Payment.tenant_id == tenant_id,
                    Payment.booking_id == booking.id,
                    Payment.installment_id == installment.id,
                    Payment.status == "Verified",
                ).all()
                linked_ids = [item.id for item in linked_verified]
                linked_refunds = db.query(PaymentRefund).filter(
                    PaymentRefund.tenant_id == tenant_id,
                    PaymentRefund.booking_id == booking.id,
                    PaymentRefund.payment_id.in_(linked_ids) if linked_ids else PaymentRefund.payment_id == None,
                    PaymentRefund.status == "Processed",
                ).all()
                received_for_installment = sum((Decimal(str(item.amount)) for item in linked_verified), Decimal("0.00"))
                refunded_for_installment = sum((Decimal(str(item.amount)) for item in linked_refunds), Decimal("0.00"))
                remaining_for_installment = max(Decimal("0.00"), Decimal(str(installment.amount)) - received_for_installment + refunded_for_installment)
                if Decimal(str(payment.amount)) > remaining_for_installment:
                    raise HTTPException(status_code=409, detail=f"This payment exceeds the linked instalment's remaining balance of {remaining_for_installment:.2f}.")

        before_data = payment_snapshot(payment)
        payment.status = payload.status
        if payload.status == "Verified":
            # A verified token payment confirms a standard booking automatically.
            # Customer-portal bookings still require the portal's required buyer,
            # hold, and agreement checks before the state transition.
            db.flush()
            verified_total = db.query(func.coalesce(func.sum(Payment.amount), 0)).filter(
                Payment.tenant_id == tenant_id, Payment.booking_id == booking.id,
                Payment.status == "Verified",
            ).scalar()
            refund_total = db.query(func.coalesce(func.sum(PaymentRefund.amount), 0)).filter(
                PaymentRefund.tenant_id == tenant_id, PaymentRefund.booking_id == booking.id,
                PaymentRefund.status == "Processed",
            ).scalar()
            net_received = Decimal(str(verified_total or 0)) - Decimal(str(refund_total or 0))
            agency_request = None
            if booking.source_agency_id is not None:
                from app.models.agency_workflow import AgencySaleBookingRequest

                agency_request = (
                    db.query(AgencySaleBookingRequest)
                    .filter(
                        AgencySaleBookingRequest.booking_id == booking.id,
                        AgencySaleBookingRequest.company_tenant_id == tenant_id,
                    )
                    .first()
                )
            if (
                agency_request is not None
                and booking.status == "Pending"
                and net_received >= Decimal(str(booking.booking_amount))
            ):
                # Agency-sourced sale: confirm through the agency workflow so the buyer is added to
                # Contacts, the property is marked Booked and the agency's request is closed out.
                # That path also requires the signed sale agreement; until then the booking stays
                # Pending and staff confirm it from Agency Collaboration once it is signed.
                if agency_request.agreement_status == "Signed":
                    from app.services.agency_workflow import company_confirm_agency_sale_booking

                    company_confirm_agency_sale_booking(db, tenant_id, user_id, agency_request.id)
            elif booking.status == "Pending" and net_received >= Decimal(str(booking.booking_amount)):
                journey = db.query(CustomerBookingRequest).filter(
                    CustomerBookingRequest.tenant_id == tenant_id,
                    CustomerBookingRequest.booking_id == booking.id,
                ).with_for_update().first()
                journey_ready = journey is None or (
                    journey.status == "Approved"
                    and journey.hold_expires_at is not None
                    and journey.hold_expires_at > utcnow_naive()
                    and booking.buyer_details_submitted_at is not None
                    and journey.agreement_status == "Verified"
                    and journey.agreement_verified_at is not None
                )
                if journey_ready:
                    booking.status = "Confirmed"
                    booking.updated_at = utcnow_naive()
                    notify_booking_customer(
                        db, tenant_id, booking.id, "Booking confirmed",
                        "Your token payment has been verified and your booking is now confirmed.",
                        "booking_confirmed", "bookings", booking.id,
                    )
                    log_audit(
                        db, tenant_id, user_id, "AUTO_CONFIRM", "bookings", booking.id,
                        "Booking automatically confirmed after verified token payment",
                        after_data={"status": "Confirmed", "verified_token_amount": str(net_received)},
                    )
                    if journey:
                        journey.status = "Confirmed"
                        journey.final_confirmed_at = utcnow_naive()
                        journey.hold_expires_at = None
        if payload.status != "Under Verification":
            # Only a closing decision (Verified / Rejected / Failed) records who decided and when.
            payment.verified_by = user_id
            payment.verified_at = utcnow_naive()
        if payload.notes is not None:
            payment.notes = payload.notes
        payment.updated_at = utcnow_naive()

        if payload.status == "Verified" and payment.installment_id is not None:
            installment = db.query(PaymentPlanInstallment).filter(
                PaymentPlanInstallment.id == payment.installment_id,
                PaymentPlanInstallment.tenant_id == tenant_id,
            ).with_for_update().first()
            if installment:
                db.flush()  # make this payment's new status visible to the recompute below
                booking_payments = db.query(Payment).filter(Payment.tenant_id == tenant_id, Payment.booking_id == booking.id).all()
                booking_refunds = db.query(PaymentRefund).filter(PaymentRefund.tenant_id == tenant_id, PaymentRefund.booking_id == booking.id, PaymentRefund.status == "Processed").all()
                sync_installment_status(installment, booking_payments, booking_refunds)
                installment.updated_at = utcnow_naive()

        notification = {
            "Verified": ("Payment verified", f"Your payment of {payment.amount} has been verified.", "payment_verified"),
            "Rejected": ("Payment rejected", f"Your payment of {payment.amount} was rejected. Please review the payment details or contact support.", "payment_rejected"),
            "Failed": ("Payment failed", f"Your payment of {payment.amount} did not go through. Please check the payment details or contact support.", "payment_failed"),
            "Under Verification": ("Payment under verification", f"Our finance team has started verifying your payment of {payment.amount}.", "payment_under_verification"),
        }[payload.status]
        notify_booking_customer(db, tenant_id, booking.id, notification[0], notification[1], notification[2], "payments", payment.id)
        if booking.source_agency_id is not None and payload.status != "Under Verification":
            # Same notice the agency gets when finance decides from Agency Collaboration.
            from app.services.agency_collaboration import notify_agency

            notify_agency(
                db,
                booking.source_agency_id,
                f"payment_{payload.status.lower()}",
                f"Booking payment {payload.status}",
                f"Payment {payment.transaction_reference} ({payment.amount}) was marked {payload.status} by company finance.",
                connection_id=booking.agency_connection_id,
                property_id=booking.property_id,
            )

        audit_payment(
            db,
            tenant_id,
            user_id,
            "UPDATE",
            payment,
            f"Payment {payload.status.lower()} for booking {booking.id}.",
            before_data=before_data,
        )

        db.commit()
        db.refresh(payment)
        return payment

    except HTTPException:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise
