"""Train local NPK 7-in-1 ML models (Crop Recommender, Fertilizer Recommender, Fertility Yield).

Datasets used (all stored in ../../datasets/):
  1. Crop_recommendation.csv (2,200 rows) -> crop_model.joblib
     Features: N, P, K, temperature, humidity, ph, rainfall
  2. Crop_Yield_Fertilizer.csv (25,000 rows) -> fertilizer_model.joblib + yield_npk_model.joblib
     Features: N, P, K, temperature, humidity, ph, crop_idx
  3. crop_npk_targets.csv -> npk_models_meta.json (per-crop ideal N/P/K/pH/moisture bands)

Run from repo root or backend/:
    python backend/ml/train_npk_models.py
"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor
from sklearn.metrics import accuracy_score, f1_score, r2_score, root_mean_squared_error
from sklearn.model_selection import StratifiedKFold, cross_val_score, train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder

HERE = Path(__file__).resolve().parent
DATA_DIR = HERE.parent.parent / "datasets"
ARTIFACTS = HERE / "artifacts"
ARTIFACTS.mkdir(parents=True, exist_ok=True)


# SoilEdge crop names mapped to canonical Crop_Yield_Fertilizer labels
CROP_ALIAS_MAP = {
    "wheat": "maize",
    "cereals": "maize",
    "tomato": "kidneybeans",
    "potato": "kidneybeans",
    "chilli": "kidneybeans",
    "vegetables": "kidneybeans",
    "pulses": "chickpea",
    "sugarcane": "rice",
    "general": "maize",
    "paddy": "rice",
}


def train_crop_model() -> dict:
    """Train RandomForest crop recommender on Crop_recommendation.csv."""
    df = pd.read_csv(DATA_DIR / "Crop_recommendation.csv")
    features = ["N", "P", "K", "temperature", "humidity", "ph", "rainfall"]
    X = df[features]
    y = df["label"].astype(str)

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=42, stratify=y
    )

    clf = RandomForestClassifier(
        n_estimators=150,
        max_depth=16,
        min_samples_leaf=2,
        random_state=42,
        n_jobs=-1,
    )
    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
    cv_acc = float(cross_val_score(clf, X, y, cv=cv, scoring="accuracy").mean())

    clf.fit(X_train, y_train)
    preds = clf.predict(X_test)
    test_acc = float(accuracy_score(y_test, preds))

    # Refit on full dataset for deployment
    clf.fit(X, y)
    out_path = ARTIFACTS / "crop_model.joblib"
    joblib.dump({"model": clf, "features": features, "classes": list(clf.classes_)}, out_path)

    return {
        "artifact": out_path.name,
        "rows": len(df),
        "n_classes": int(y.nunique()),
        "test_accuracy": round(test_acc, 4),
        "cv_5fold_accuracy": round(cv_acc, 4),
        "features": features,
    }


def train_fertilizer_and_yield_models() -> tuple[dict, dict]:
    """Train Fertilizer Recommender and NPK Fertility Yield Regressor on Crop_Yield_Fertilizer.csv."""
    df = pd.read_csv(DATA_DIR / "Crop_Yield_Fertilizer.csv")
    num_features = ["N", "P", "K", "temperature", "humidity", "ph"]
    cat_features = ["label"]
    all_features = num_features + cat_features

    X = df[all_features]
    y_fert = df["fertilizer"].astype(str)
    y_yield = df["yield"].astype(float)

    pre = ColumnTransformer(
        transformers=[
            ("num", "passthrough", num_features),
            ("cat", OneHotEncoder(handle_unknown="ignore"), cat_features),
        ]
    )

    # 1. Fertilizer Classifier
    Xf_tr, Xf_te, yf_tr, yf_te = train_test_split(
        X, y_fert, test_size=0.2, random_state=42, stratify=y_fert
    )
    fert_pipe = Pipeline(
        [
            ("pre", pre),
            (
                "clf",
                RandomForestClassifier(
                    n_estimators=120,
                    max_depth=18,
                    min_samples_leaf=3,
                    class_weight="balanced_subsample",
                    random_state=42,
                    n_jobs=-1,
                ),
            ),
        ]
    )
    fert_pipe.fit(Xf_tr, yf_tr)
    f_preds = fert_pipe.predict(Xf_te)
    fert_acc = float(accuracy_score(yf_te, f_preds))
    fert_f1 = float(f1_score(yf_te, f_preds, average="macro"))

    fert_pipe.fit(X, y_fert)
    fert_path = ARTIFACTS / "fertilizer_model.joblib"
    joblib.dump(
        {
            "model": fert_pipe,
            "features": all_features,
            "classes": list(fert_pipe.named_steps["clf"].classes_),
            "crop_alias_map": CROP_ALIAS_MAP,
        },
        fert_path,
    )

    fert_meta = {
        "artifact": fert_path.name,
        "rows": len(df),
        "classes": list(fert_pipe.named_steps["clf"].classes_),
        "test_accuracy": round(fert_acc, 4),
        "test_macro_f1": round(fert_f1, 4),
        "features": all_features,
    }

    # 2. NPK Fertility Yield Regressor (predicts relative yield index 0..100 & t/ha factor)
    Xy_tr, Xy_te, yy_tr, yy_te = train_test_split(X, y_yield, test_size=0.2, random_state=42)
    yield_pipe = Pipeline(
        [
            ("pre", pre),
            (
                "reg",
                RandomForestRegressor(
                    n_estimators=100,
                    max_depth=16,
                    min_samples_leaf=4,
                    random_state=42,
                    n_jobs=-1,
                ),
            ),
        ]
    )
    yield_pipe.fit(Xy_tr, yy_tr)
    y_preds = yield_pipe.predict(Xy_te)
    y_r2 = float(r2_score(yy_te, y_preds))
    y_rmse = float(root_mean_squared_error(yy_te, y_preds))

    yield_pipe.fit(X, y_yield)
    yield_path = ARTIFACTS / "yield_npk_model.joblib"
    joblib.dump(
        {
            "model": yield_pipe,
            "features": all_features,
            "mean_yield_index": float(y_yield.mean()),
            "crop_alias_map": CROP_ALIAS_MAP,
        },
        yield_path,
    )

    yield_meta = {
        "artifact": yield_path.name,
        "rows": len(df),
        "test_r2": round(y_r2, 4),
        "test_rmse_index": round(y_rmse, 4),
        "mean_yield_index": round(float(y_yield.mean()), 2),
        "features": all_features,
    }

    return fert_meta, yield_meta


def build_crop_targets() -> dict:
    """Build per-crop ideal N/P/K/pH/moisture table from crop_npk_targets.csv + agronomic defaults."""
    df = pd.read_csv(DATA_DIR / "crop_npk_targets.csv")
    targets = {}
    for _, row in df.iterrows():
        crop = str(row["Crop"]).strip().lower()
        targets[crop] = {
            "n_mg_kg": int(row["N"]),
            "p_mg_kg": int(row["P"]),
            "k_mg_kg": int(row["K"]),
            "ph_target": float(row["pH"]),
            "moisture_target": float(row["soil_moisture"]),
        }

    # Add SoilEdge canonical crops not directly in the 22-crop table
    extra_crops = {
        "wheat": {"n_mg_kg": 100, "p_mg_kg": 50, "k_mg_kg": 40, "ph_target": 6.5, "moisture_target": 45.0},
        "tomato": {"n_mg_kg": 100, "p_mg_kg": 60, "k_mg_kg": 60, "ph_target": 6.5, "moisture_target": 60.0},
        "potato": {"n_mg_kg": 110, "p_mg_kg": 60, "k_mg_kg": 80, "ph_target": 5.8, "moisture_target": 60.0},
        "chilli": {"n_mg_kg": 90, "p_mg_kg": 50, "k_mg_kg": 50, "ph_target": 6.5, "moisture_target": 50.0},
        "sugarcane": {"n_mg_kg": 140, "p_mg_kg": 60, "k_mg_kg": 80, "ph_target": 6.8, "moisture_target": 65.0},
        "vegetables": {"n_mg_kg": 90, "p_mg_kg": 50, "k_mg_kg": 55, "ph_target": 6.5, "moisture_target": 55.0},
        "cereals": {"n_mg_kg": 90, "p_mg_kg": 45, "k_mg_kg": 35, "ph_target": 6.5, "moisture_target": 45.0},
        "pulses": {"n_mg_kg": 30, "p_mg_kg": 55, "k_mg_kg": 30, "ph_target": 6.5, "moisture_target": 45.0},
        "general": {"n_mg_kg": 80, "p_mg_kg": 45, "k_mg_kg": 45, "ph_target": 6.5, "moisture_target": 50.0},
    }
    for k, v in extra_crops.items():
        targets.setdefault(k, v)
    return targets


def main() -> None:
    crop_meta = train_crop_model()
    fert_meta, yield_meta = train_fertilizer_and_yield_models()
    crop_targets = build_crop_targets()

    meta = {
        "trained_at": datetime.utcnow().isoformat() + "Z",
        "crop_recommender": crop_meta,
        "fertilizer_recommender": fert_meta,
        "yield_npk_regressor": yield_meta,
        "crop_alias_map": CROP_ALIAS_MAP,
        "crop_npk_targets": crop_targets,
    }
    meta_path = ARTIFACTS / "npk_models_meta.json"
    meta_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in meta.items() if k != "crop_npk_targets"}, indent=2))
    print(f"Saved crop targets for {len(crop_targets)} crops to {meta_path}")


if __name__ == "__main__":
    main()
