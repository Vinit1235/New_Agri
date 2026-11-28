"""AI-powered crop disease & pest detection via Gemini Vision.

POST /api/fields/{field_id}/disease-detect
  — accepts multipart/form-data with an image file
  — sends the image to Gemini and returns a structured diagnosis
"""
from __future__ import annotations

import base64
import logging
from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..auth import get_current_user
from ..config import get_settings
from ..database import get_db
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


@router.post("/{field_id}/disease-detect", response_model=DiseaseOut)
async def disease_detect(
    field_id: int,
    image: UploadFile = File(..., description="Crop/plant image (JPEG, PNG, WebP)"),
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    """Upload a plant image and receive an AI-powered disease/pest diagnosis."""
    _owned_field(field_id, user, db)  # ownership check only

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

    settings = get_settings()
    api_key: Optional[str] = settings.gemini_api_key

    if not api_key:
        return _fallback_response("Gemini API key not configured")

    try:
        import google.genai as genai  # type: ignore

        client = genai.Client(api_key=api_key)
        b64 = base64.b64encode(raw).decode()
        mime = image.content_type or "image/jpeg"

        response = client.models.generate_content(
            model="gemini-2.0-flash",
            contents=[
                {"role": "user", "parts": [
                    {"text": _PROMPT},
                    {"inline_data": {"mime_type": mime, "data": b64}},
                ]},
            ],
        )
        text: str = response.text.strip()

        # Strip markdown code fences if present
        if text.startswith("```"):
            text = text.split("```")[1]
            if text.startswith("json"):
                text = text[4:]

        import json
        parsed = json.loads(text)
        return DiseaseOut(
            disease=str(parsed.get("disease", "unknown")),
            confidence=float(parsed.get("confidence", 0.5)),
            severity=str(parsed.get("severity", "mild")),
            treatment=str(parsed.get("treatment", "Consult an agronomist.")),
            symptoms=str(parsed.get("symptoms", "See image.")),
            source="gemini-vision",
        )

    except Exception as exc:
        logger.warning("Disease detection failed: %s", exc)
        return _fallback_response(str(exc)[:120])
