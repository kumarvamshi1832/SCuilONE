"""Validated Cloudinary file upload helper for Health Insurance documents (reuses documents.py rules)."""
from __future__ import annotations

import io
from pathlib import Path
from uuid import UUID, uuid4

import app.core.cloudinary_config  # noqa: F401
import cloudinary.uploader
from fastapi import HTTPException, UploadFile, status
from PIL import Image, UnidentifiedImageError

from app.routes.documents import (
    ALLOWED_EXTENSIONS,
    ALLOWED_IMAGE_FORMATS,
    ALLOWED_IMAGE_TYPES,
    MAX_FILE_SIZE,
)


async def upload_insurance_document(
    file: UploadFile,
    *,
    tenant_id: UUID,
    folder: str,
) -> tuple[str, str]:
    """Validate file extension, size, and magic bytes, then upload to Cloudinary.

    Returns (clean_file_name, secure_url).
    """
    raw_name = (file.filename or "").strip()
    if not raw_name:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="File name is required.")

    clean_name = Path(raw_name).name
    extension = Path(clean_name).suffix.lower()
    if extension not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file type '{extension}'.",
        )

    contents = await file.read(MAX_FILE_SIZE + 1)
    if not contents:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Please select a file.")
    if len(contents) > MAX_FILE_SIZE:
        raise HTTPException(status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail="File must be 5 MB or smaller.")

    content_type = file.content_type or "application/octet-stream"
    if extension in {".jpg", ".jpeg", ".png", ".webp"}:
        if content_type not in ALLOWED_IMAGE_TYPES:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid image content type.")
        try:
            image = Image.open(io.BytesIO(contents))
            image.verify()
            image = Image.open(io.BytesIO(contents))
            if image.format not in ALLOWED_IMAGE_FORMATS:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid image format.")
        except (UnidentifiedImageError, OSError):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="The uploaded file is not a valid image.")
    elif extension == ".pdf":
        if not contents.startswith(b"%PDF-"):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid PDF file.")
    elif extension in {".doc", ".docx", ".xls", ".xlsx"}:
        if extension in {".docx", ".xlsx"}:
            if not contents.startswith(b"PK"):
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid Office document.")
        elif not contents.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid Office document.")
    elif extension == ".txt":
        try:
            contents.decode("utf-8")
        except UnicodeDecodeError:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid text file encoding.")

    storage_public_id = f"scuilone/insurance/{tenant_id}/{folder}/{uuid4().hex}"
    resource_type = "image" if extension in {".jpg", ".jpeg", ".png", ".webp"} else "raw"

    try:
        upload_result = cloudinary.uploader.upload(
            io.BytesIO(contents),
            resource_type=resource_type,
            type="authenticated",
            public_id=storage_public_id,
            overwrite=False,
            use_filename=False,
            unique_filename=False,
        )
    except Exception:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Document upload failed.")

    file_url = upload_result.get("secure_url")
    if not file_url:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Document upload did not return a URL.")

    return clean_name, file_url
