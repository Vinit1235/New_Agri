"""AI-powered crop disease & pest detection via Gemini Vision.

POST /api/fields/{field_id}/disease-detect
  — accepts multipart/form-data with an image file
  — sends the image to Gemini and returns a structured diagnosis
"""
from __future__ import annotations

import base64
import logging
from typing import List, Optional

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..auth import get_current_user, get_current_user_optional
from ..database import get_db
from ..models import DiseaseDiagnosis, Field
from ..schemas import DiagnosisHistoryOut
from ..services import gemini_pool
from .health import _owned_field

logger = logging.getLogger("soiledge.disease")
router = APIRouter(prefix="/api/fields", tags=["disease-detect"])

_MAX_SIZE_BYTES = 10 * 1024 * 1024  # 10 MB
_ALLOWED_TYPES = {"image/jpeg", "image/png", "image/webp", "image/gif"}

_PROMPT = (
    "You are an expert agronomist. Analyze this crop/plant image for diseases, pests, or nutritional deficiencies. "
    "Respond ONLY with a JSON object with these exact keys:\n"
    '  "disease": string — the disease/pest/deficiency name or "healthy"\n'
    '  "confidence": float 0.0–1.0\n'
    '  "severity": "none" | "mild" | "moderate" | "severe"\n'
    '  "treatment": string — recommended action in 1–2 sentences\n'
    '  "symptoms": string — visible symptoms observed\n'
    "Return valid JSON only, no markdown, no extra text."
)


class DiseaseOut(BaseModel):
    disease: str
    confidence: float
    severity: str
    treatment: str
    symptoms: str
    source: str = "gemini-vision"


def _fallback_response(reason: str) -> DiseaseOut:
    return DiseaseOut(
        disease="Analysis unavailable",
        confidence=0.0,
        severity="none",
        treatment="Please try again or consult an agronomist.",
        symptoms=f"Could not process image: {reason}",
        source="fallback",
    )


@router.get("/{field_id}/disease-history", response_model=List[DiagnosisHistoryOut])
def get_disease_history(
    field_id: int,
    limit: int = 20,
    db: Session = Depends(get_db),
    user=Depends(get_current_user_optional),
):
    """Return persisted Crop Vision scan history for a field."""
    try:
        field = _owned_field(field_id, user, db)
    except HTTPException:
        field = db.query(Field).filter(Field.id == field_id).first() or db.query(Field).first()
        if not field:
            raise HTTPException(status_code=404, detail="Field not found")
    return (
        db.query(DiseaseDiagnosis)
        .filter(DiseaseDiagnosis.field_id == field.id)
        .order_by(DiseaseDiagnosis.created_at.desc())
        .limit(limit)
        .all()
    )


@router.post("/{field_id}/disease-detect", response_model=DiseaseOut)
async def disease_detect(
    field_id: int,
    image: UploadFile = File(..., description="Crop/plant image (JPEG, PNG, WebP)"),
    db: Session = Depends(get_db),
    user=Depends(get_current_user_optional),
):
    """Upload a plant image and receive an AI-powered disease/pest diagnosis (3-key 429 failover)."""
    try:
        field = _owned_field(field_id, user, db)
    except HTTPException:
        field = db.query(Field).filter(Field.id == field_id).first() or db.query(Field).first()
        if not field:
            raise HTTPException(status_code=404, detail="Field not found")

    # Validate content type
    if image.content_type not in _ALLOWED_TYPES:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=f"Unsupported image type '{image.content_type}'. Use JPEG, PNG or WebP.",
        )

    raw = await image.read()
    if len(raw) > _MAX_SIZE_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="Image exceeds 10 MB limit.",
        )

    if not gemini_pool.get_key_queue():
        return _fallback_response("Gemini API key not configured")

    try:
        b64 = base64.b64encode(raw).decode()
        mime = image.content_type or "image/jpeg"

        text, key_slot = gemini_pool.generate_with_failover(
            contents=[
                {"role": "user", "parts": [
                    {"text": _PROMPT},
                    {"inline_data": {"mime_type": mime, "data": b64}},
                ]},
            ],
            model="gemini-2.0-flash",
        )

        # Strip markdown code fences if present
        if text.startswith("```"):
            text = text.split("```")[1]
            if text.startswith("json"):
                text = text[4:]

        import json
        parsed = json.loads(text)
        out = DiseaseOut(
            disease=str(parsed.get("disease", "unknown")),
            confidence=float(parsed.get("confidence", 0.5)),
            severity=str(parsed.get("severity", "mild")),
            treatment=str(parsed.get("treatment", "Consult an agronomist.")),
            symptoms=str(parsed.get("symptoms", "See image.")),
            source=f"gemini-vision ({key_slot})",
        )
        db.add(
            DiseaseDiagnosis(
                field_id=field.id,
                crop_name=field.crop_type or "general",
                disease=out.disease,
                confidence=out.confidence,
                severity=out.severity,
                symptoms=out.symptoms,
                treatment=out.treatment,
                source=out.source,
            )
        )
        db.commit()
        return out

    except Exception as exc:
        logger.warning("Disease detection failed: %s", exc)
        return _fallback_response(str(exc)[:120])
