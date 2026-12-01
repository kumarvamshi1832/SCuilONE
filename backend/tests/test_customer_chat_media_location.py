import uuid
from unittest.mock import patch

from app.models.customer_chat import CustomerChatConversation, CustomerChatParticipant
from app.models.permission import Permission
from app.models.role import Role
from app.models.role_permission import RolePermission
from app.routes import customer_chat as customer_chat_route


def _seed_conversation(db_session, t1):
    # Ensure customer_chat.access permission exists and is granted to Tenant Owner in SQLite test DB
    owner_role = db_session.query(Role).filter(Role.name == "Tenant Owner").first()
    perm = db_session.query(Permission).filter(Permission.name == "customer_chat.access").first()
    if not perm:
        perm = Permission(id=uuid.uuid4(), name="customer_chat.access", description="customer_chat.access")
        db_session.add(perm)
        db_session.flush()
    if owner_role:
        rp = (
            db_session.query(RolePermission)
            .filter(RolePermission.role_id == owner_role.id, RolePermission.permission_id == perm.id)
            .first()
        )
        if not rp:
            db_session.add(RolePermission(role_id=owner_role.id, permission_id=perm.id))

    conv = CustomerChatConversation(
        id=uuid.uuid4(),
        tenant_id=t1["tenant"].id,
        portal_user_id=t1["portal_user"].id,
        account_id=t1["account"].id,
        contact_id=t1["contact"].id,
        original_inviter_user_id=t1["staff"].id,
        primary_assignee_user_id=t1["staff"].id,
        status="Open",
    )
    db_session.add(conv)
    db_session.flush()
    db_session.add(
        CustomerChatParticipant(
            id=uuid.uuid4(),
            tenant_id=t1["tenant"].id,
            conversation_id=conv.id,
            user_id=t1["staff"].id,
            is_inviter=True,
            is_primary=True,
            status="Active",
        )
    )
    db_session.commit()
    return conv


def test_customer_chat_text_location_images_and_files(db_session, seed_world, api_client_factory):
    t1 = seed_world["t1"]
    conv = _seed_conversation(db_session, t1)

    def _override_db():
        yield db_session

    staff_client = api_client_factory(staff_ctx=t1["staff_ctx"])
    staff_client._overrides[customer_chat_route.get_db] = _override_db

    # 1. Staff sends a WhatsApp-style property location pin
    loc_res = staff_client.post(
        f"/api/v1/customer-chat/conversations/{conv.id}/messages",
        json={
            "message_type": "location",
            "latitude": 17.4968,
            "longitude": 78.3614,
            "location_label": "Green Valley Residency, Miyapur",
            "content": "Site visit entrance gate",
        },
    )
    assert loc_res.status_code == 201, loc_res.text
    loc_body = loc_res.json()
    assert loc_body["message_type"] == "location"
    assert loc_body["location"]["label"] == "Green Valley Residency, Miyapur"
    assert "google.com/maps?q=17.4968,78.3614" in loc_body["location"]["maps_url"]

    # 2. Staff uploads an image (mocking Cloudinary)
    with patch.object(
        customer_chat_route.cloudinary.uploader,
        "upload",
        return_value={
            "secure_url": "https://res.cloudinary.com/demo/image/upload/flat_a504.jpg",
            "public_id": "chat/flat_a504",
        },
    ):
        img_res = staff_client.post(
            f"/api/v1/customer-chat/conversations/{conv.id}/attachments",
            files={"file": ("flat_a504.jpg", b"\xff\xd8\xff\xe0fake-jpeg-bytes", "image/jpeg")},
            data={"caption": "Balcony view from Flat A-504"},
        )
    assert img_res.status_code == 201, img_res.text
    img_body = img_res.json()
    assert img_body["message_type"] == "image"
    assert img_body["attachment"]["url"].endswith("flat_a504.jpg")
    assert img_body["content"] == "Balcony view from Flat A-504"

    # 3. Customer uploads a PDF file from Customer Portal
    portal_client = api_client_factory(portal_ctx=t1["portal_ctx"])
    portal_client._overrides[customer_chat_route.get_db] = _override_db
    with patch.object(
        customer_chat_route.cloudinary.uploader,
        "upload",
        return_value={
            "secure_url": "https://res.cloudinary.com/demo/raw/upload/pan_card.pdf",
            "public_id": "chat/pan_card",
        },
    ):
        pdf_res = portal_client.post(
            "/api/v1/customer-portal/chat/attachments",
            files={"file": ("pan_card.pdf", b"%PDF-1.4 fake pdf", "application/pdf")},
            data={"caption": "KYC document attached"},
        )
    assert pdf_res.status_code == 201, pdf_res.text
    assert pdf_res.json()["message_type"] == "file"
    assert pdf_res.json()["attachment"]["mime_type"] == "application/pdf"

    # 4. Reject disallowed file types (e.g., .exe)
    bad_res = portal_client.post(
        "/api/v1/customer-portal/chat/attachments",
        files={"file": ("malware.exe", b"MZ...", "application/octet-stream")},
    )
    assert bad_res.status_code == 400

    # 5. Customer fetches full conversation and sees all 3 message types
    conv_res = portal_client.get("/api/v1/customer-portal/chat/conversation")
    assert conv_res.status_code == 200
    types = [m["message_type"] for m in conv_res.json()["messages"]]
    assert types == ["location", "image", "file"]