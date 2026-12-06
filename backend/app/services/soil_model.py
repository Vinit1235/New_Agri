"""Soil AI classification, NPK fertilizer recommendation, and crop recommendation.

Combines:
  1. Edge-mirrored CART decision tree (model_tree.json) using (ph, temperature, moisture, ec)
     with graceful fallback to moisture + temperature rules when pH/EC are absent.
  2. Local RandomForest Fertilizer Recommender (fertilizer_model.joblib) trained on 25K
     NPK + pH + climate rows, plus quantitative kg/ha Urea / DAP / MOP dosage calculation
     against crop-specific NPK targets.
  3. Local RandomForest Crop Recommender (crop_model.joblib) trained on Crop_recommendation.csv.
  4. NPK Fertility Yield Regressor (yield_npk_model.joblib) for yield_pred enrichment.

Action codes (aligned with ESP32 model_tree.c):
  0 = Maintain regular soil monitoring (plus fertigation if soil safe & NPK deficient)
  1 = Improve irrigation scheduling
  2 = Use salt-tolerant crops / soil amendment
  3 = Apply leaching and drainage control
  4 = Immediate reclamation / salinity control
"""
from __future__ import annotations

import json
import logging
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Optional

try:
    import joblib
    import pandas as pd
    _ML_LIBS_AVAILABLE = True
except ImportError:
    joblib = None  # type: ignore
    pd = None  # type: ignore
    _ML_LIBS_AVAILABLE = False

logger = logging.getLogger("soiledge.soil_model")

ARTIFACTS = Path(__file__).resolve().parent.parent.parent / "ml" / "artifacts"
META_PATH = ARTIFACTS / "model_meta.json"
TREE_PATH = ARTIFACTS / "model_tree.json"
NPK_META_PATH = ARTIFACTS / "npk_models_meta.json"
FERT_MODEL_PATH = ARTIFACTS / "fertilizer_model.joblib"
CROP_MODEL_PATH = ARTIFACTS / "crop_model.joblib"
YIELD_NPK_PATH = ARTIFACTS / "yield_npk_model.joblib"

ACTION_NAMES = {
    0: "Maintain regular soil monitoring",
    1: "Improve irrigation scheduling",
    2: "Use salt-tolerant crops / soil amendment",
    3: "Apply leaching and drainage control",
    4: "Immediate reclamation / salinity control",
}


@lru_cache(maxsize=1)
def _load_tree() -> Optional[dict]:
    if TREE_PATH.exists():
        try:
            return json.loads(TREE_PATH.read_text(encoding="utf-8"))
        except Exception as exc:
            logger.warning("Failed to load model_tree.json: %s", exc)
    return None


@lru_cache(maxsize=1)
def _load_npk_meta() -> dict:
    if NPK_META_PATH.exists():
        try:
            return json.loads(NPK_META_PATH.read_text(encoding="utf-8"))
        except Exception as exc:
            logger.warning("Failed to load npk_models_meta.json: %s", exc)
    return {}


@lru_cache(maxsize=1)
def _load_joblib(path: Path) -> Optional[dict]:
    if not _ML_LIBS_AVAILABLE:
        return None
    if path.exists():
        try:
            return joblib.load(path)
        except Exception as exc:
            logger.warning("Failed to load %s: %s", path.name, exc)
    return None


def _predict_tree(node: Any, features: Dict[str, float]) -> int:
    if isinstance(node, int):
        return node
    val = float(features.get(node["f"], 0.0))
    if val <= float(node["t"]):
        return _predict_tree(node["l"], features)
    return _predict_tree(node["r"], features)


def classify(
    temperature: float,
    moisture: float,
    ph: Optional[float] = None,
    ec_dsm: Optional[float] = None,
) -> int:
    """Classify soil state into 0..4 action codes.

    Uses the 4-feature CART decision tree when pH and EC are supplied (NPK 7-in-1),
    and falls back to moisture/temperature thresholds for legacy 2-sensor nodes.
    """
    if ph is not None and ec_dsm is not None:
        if ec_dsm >= 8.0:
            return 4  # Critical salinity reclamation
        tree = _load_tree()
        if tree is not None:
            return _predict_tree(
                tree,
                {
                    "ph": float(ph),
                    "temperature": float(temperature),
                    "moisture": float(moisture),
                    "ec": float(ec_dsm),
                },
            )

    # Fallback: legacy moisture + temperature thresholds
    if moisture < 10:
        return 4
    if temperature > 40 and moisture < 25:
        return 3
    if moisture < 20:
        return 1
    if moisture > 70:
        return 2
    return 0


def action_name(code: int) -> str:
    return ACTION_NAMES.get(code, f"action_{code}")


def get_crop_npk_target(crop_type: Optional[str]) -> Dict[str, float]:
    """Return ideal N/P/K (mg/kg), pH, and moisture target for a crop."""
    meta = _load_npk_meta()
    targets = meta.get("crop_npk_targets", {})
    key = (crop_type or "general").strip().lower()
    if key in targets:
        return targets[key]
    return targets.get(
        "general",
        {"n_mg_kg": 80, "p_mg_kg": 45, "k_mg_kg": 45, "ph_target": 6.5, "moisture_target": 50.0},
    )


def derive_pump_fertilizer(
    action: int,
    moisture: Optional[float] = None,
    ph: Optional[float] = None,
    ec_dsm: Optional[float] = None,
    nitrogen: Optional[float] = None,
    phosphorus: Optional[float] = None,
    potassium: Optional[float] = None,
    crop_type: Optional[str] = "general",
) -> tuple[bool, bool]:
    """Map the action + NPK 7-in-1 soil telemetry to (pump, fertilizer) booleans."""
    if action in (1, 3, 4):
        return True, False

    if action == 0 and moisture is not None and 18.0 <= moisture <= 45.0:
        # Check salinity and pH safety before allowing fertigation
        if ec_dsm is not None and ec_dsm >= 2.2:
            return False, False
        if ph is not None and not (5.8 <= ph <= 7.8):
            return False, False

        # If NPK readings are available, only open fertilizer valve when deficient
        if nitrogen is not None and phosphorus is not None and potassium is not None:
            t = get_crop_npk_target(crop_type)
            needs_n = nitrogen < 0.80 * t["n_mg_kg"]
            needs_p = phosphorus < 0.80 * t["p_mg_kg"]
            needs_k = potassium < 0.80 * t["k_mg_kg"]
            return False, bool(needs_n or needs_p or needs_k)

        return False, True

    return False, False


def _canonical_crop_for_model(crop_type: Optional[str], alias_map: dict) -> str:
    key = (crop_type or "general").strip().lower()
    return alias_map.get(key, key)


def recommend_fertilizer(
    *,
    nitrogen: float,
    phosphorus: float,
    potassium: float,
    temperature: float,
    humidity: float,
    ph: float,
    moisture: Optional[float] = None,
    ec_dsm: Optional[float] = None,
    crop_type: str = "general",
) -> Dict[str, Any]:
    """Predict primary fertilizer class + compute quantitative kg/ha N/P/K deficits."""
    target = get_crop_npk_target(crop_type)

    # Convert mg/kg (ppm) in top 15 cm furrow slice (~2.24e6 kg soil/ha) to kg/ha
    # Note: many IoT NPK probes already approximate available mg/kg; 1.0x-2.24x factor.
    # We report deficits directly in mg/kg and standard agronomic kg/ha (x 2.24, capped sensibly).
    n_def_ppm = max(0.0, target["n_mg_kg"] - nitrogen)
    p_def_ppm = max(0.0, target["p_mg_kg"] - phosphorus)
    k_def_ppm = max(0.0, target["k_mg_kg"] - potassium)

    n_def_kgha = round(n_def_ppm * 2.24, 1)
    p_def_kgha = round(p_def_ppm * 2.24, 1)
    k_def_kgha = round(k_def_ppm * 2.24, 1)

    # Product dosage conversions:
    #   DAP (18% N, 46% P2O5), Urea (46% N), MOP (60% K2O)
    dap_kgha = round(p_def_kgha / 0.46, 1) if p_def_kgha > 0 else 0.0
    n_from_dap = dap_kgha * 0.18
    rem_n_kgha = max(0.0, n_def_kgha - n_from_dap)
    urea_kgha = round(rem_n_kgha / 0.46, 1) if rem_n_kgha > 0 else 0.0
    mop_kgha = round(k_def_kgha / 0.60, 1) if k_def_kgha > 0 else 0.0

    # ML model inference
    recommended = "Balanced NPK"
    confidence = 0.0
    alternatives: List[Dict[str, Any]] = []
    source = "agronomic_rules"

    bundle = _load_joblib(FERT_MODEL_PATH)
    if bundle is not None and pd is not None:
        pipe = bundle["model"]
        alias_map = bundle.get("crop_alias_map", {})
        canon_crop = _canonical_crop_for_model(crop_type, alias_map)
        row = pd.DataFrame(
            [
                {
                    "N": float(nitrogen),
                    "P": float(phosphorus),
                    "K": float(potassium),
                    "temperature": float(temperature),
                    "humidity": float(humidity),
                    "ph": float(ph),
                    "label": canon_crop,
                }
            ]
        )
        probs = pipe.predict_proba(row)[0]
        classes = pipe.named_steps["clf"].classes_
        ranked = sorted(zip(classes, probs), key=lambda x: x[1], reverse=True)
        recommended = str(ranked[0][0])
        confidence = round(float(ranked[0][1]), 4)
        alternatives = [
            {"fertilizer": str(c), "confidence": round(float(p), 4)}
            for c, p in ranked[:3]
        ]
        source = "fertilizer_model.joblib"

    # Safety overrides / advisories from pH, EC, and moisture
    advisories: List[str] = []
    if ec_dsm is not None and ec_dsm >= 4.0:
        advisories.append(
            f"High soil salinity (EC {ec_dsm:.2f} dS/m): leach salts before applying chemical fertilizer."
        )
    elif ec_dsm is not None and ec_dsm >= 2.2:
        advisories.append(
            f"Moderate salinity (EC {ec_dsm:.2f} dS/m): split fertilizer doses and prefer low-salt sources."
        )
    if ph < 5.5:
        advisories.append(f"Acidic soil (pH {ph:.1f}): apply agricultural Lime to improve nutrient uptake.")
    elif ph > 8.0:
        advisories.append(f"Alkaline soil (pH {ph:.1f}): apply Gypsum / organic matter to lower pH.")
    if moisture is not None and moisture < 18.0:
        advisories.append("Soil too dry (<18%): irrigate lightly before fertilizing to avoid root burn.")
    if not advisories and n_def_ppm == 0 and p_def_ppm == 0 and k_def_ppm == 0:
        advisories.append("Soil N-P-K levels meet crop targets; maintain regular monitoring.")

    return {
        "recommended_fertilizer": recommended,
        "confidence": confidence,
        "alternatives": alternatives,
        "crop_type": crop_type,
        "target_npk_mg_kg": {
            "N": target["n_mg_kg"],
            "P": target["p_mg_kg"],
            "K": target["k_mg_kg"],
            "ph": target["ph_target"],
        },
        "deficit_kg_ha": {"N": n_def_kgha, "P": p_def_kgha, "K": k_def_kgha},
        "dosage_kg_ha": {"urea": urea_kgha, "dap": dap_kgha, "mop": mop_kgha},
        "advisories": advisories,
        "model_source": source,
    }


def recommend_crop(
    *,
    nitrogen: float,
    phosphorus: float,
    potassium: float,
    temperature: float,
    humidity: float,
    ph: float,
    rainfall: float = 100.0,
) -> Dict[str, Any]:
    """Recommend top-3 crops from NPK 7-in-1 + weather telemetry."""
    bundle = _load_joblib(CROP_MODEL_PATH)
    if bundle is None or pd is None:
        return {
            "recommended_crop": "maize",
            "confidence": 0.0,
            "top_crops": [],
            "model_source": "unavailable",
        }

    clf = bundle["model"]
    row = pd.DataFrame(
        [
            {
                "N": float(nitrogen),
                "P": float(phosphorus),
                "K": float(potassium),
                "temperature": float(temperature),
                "humidity": float(humidity),
                "ph": float(ph),
                "rainfall": float(rainfall),
            }
        ]
    )
    probs = clf.predict_proba(row)[0]
    ranked = sorted(zip(clf.classes_, probs), key=lambda x: x[1], reverse=True)
    return {
        "recommended_crop": str(ranked[0][0]),
        "confidence": round(float(ranked[0][1]), 4),
        "top_crops": [{"crop": str(c), "confidence": round(float(p), 4)} for c, p in ranked[:3]],
        "model_source": "crop_model.joblib",
    }


def predict_npk_yield_index(
    *,
    nitrogen: float,
    phosphorus: float,
    potassium: float,
    temperature: float,
    humidity: float,
    ph: float,
    crop_type: str = "general",
) -> Optional[Dict[str, Any]]:
    """Predict normalized fertility yield index (~0..100) from NPK + pH + climate."""
    bundle = _load_joblib(YIELD_NPK_PATH)
    if bundle is None or pd is None:
        return None
    pipe = bundle["model"]
    alias_map = bundle.get("crop_alias_map", {})
    canon_crop = _canonical_crop_for_model(crop_type, alias_map)
    row = pd.DataFrame(
        [
            {
                "N": float(nitrogen),
                "P": float(phosphorus),
                "K": float(potassium),
                "temperature": float(temperature),
                "humidity": float(humidity),
                "ph": float(ph),
                "label": canon_crop,
            }
        ]
    )
    pred = float(pipe.predict(row)[0])
    mean_idx = float(bundle.get("mean_yield_index", 51.5))
    return {
        "yield_index": round(pred, 2),
        "fertility_multiplier": round(max(0.6, min(1.4, pred / mean_idx)), 3),
    }


def model_info() -> dict:
    """Return combined metadata for edge C-tree and NPK ML models."""
    meta: dict = {}
    if META_PATH.exists():
        meta = json.loads(META_PATH.read_text(encoding="utf-8"))
    npk_meta = _load_npk_meta()
    if npk_meta:
        meta["npk_models"] = {
            k: v for k, v in npk_meta.items() if k != "crop_npk_targets"
        }
    meta["classification"] = "4-feature CART (ph, temp, moisture, ec) + moisture/temp fallback"
    meta["sensors"] = [
        "npk_7in1_rs485 (N, P, K, pH, EC, moisture, soil_temp)",
        "dht11 (air_temp, humidity)",
        "hw103_moisture_adc",
        "turbidity_ntu",
        "flow_sensor_lpm",
    ]
    return meta
