"""Export the trained scikit-learn artifacts for static browser inference."""

from __future__ import annotations

import json
import warnings
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import sklearn
from sklearn.exceptions import InconsistentVersionWarning


ROOT = Path(__file__).resolve().parents[1]
MODEL_DIR = ROOT / "models"
OUTPUT_PATH = ROOT / "frontend" / "public" / "models" / "sentiment-models.json"

# Keep this list aligned with the Taaghche notebook's training preprocessing.
PERSIAN_STOPWORDS = [
    "و", "در", "به", "از", "که", "می", "با", "برای", "این", "آن", "است", "ها", "یک", "بر", "را", "شود",
    "هر", "تا", "او", "ما", "شما", "آنها", "هم", "نیز", "اما", "اگر", "جز", "نه", "یا", "دیگر",
    "مثل", "فقط", "پس", "چون", "کنید", "کنند", "بود", "شد", "آنچه", "یکی", "ترین", "هرگز", "همه",
    "باید", "نزدیک", "همین", "یعنی", "وقتی", "خیلی", "چند", "اگرچه", "ولی", "اند", "رو", "شاید",
    "اینه", "شده", "اون", "هست", "میباشد", "می‌باشد", "همچنین", "البته",
]

MODEL_FILES = {
    "Logistic Regression": "LogisticRegression_model.pkl",
    "Linear SVM": "LinearSVM_model.pkl",
    "MultinomialNB": "MultinomialNB_model.pkl",
}


def _as_list(value: Any) -> list[Any]:
    return np.asarray(value).tolist()


def export_models() -> Path:
    vectorizer_path = MODEL_DIR / "tfidf_vectorizer.pkl"
    if not vectorizer_path.is_file():
        raise FileNotFoundError(f"Missing trained vectorizer: {vectorizer_path}")

    with warnings.catch_warnings():
        warnings.simplefilter("default", InconsistentVersionWarning)
        vectorizer = joblib.load(vectorizer_path)

        if vectorizer.analyzer != "word" or vectorizer.token_pattern != r"(?u)\b\w\w+\b":
            raise ValueError("The browser inference currently supports the trained word token pattern only")
        if vectorizer.binary or not vectorizer.use_idf or vectorizer.sublinear_tf:
            raise ValueError("The browser inference requires count-based TF-IDF with IDF weighting")
        if vectorizer.norm not in {"l2", None}:
            raise ValueError("The browser inference supports only L2 or disabled TF-IDF normalization")
        if len(vectorizer.idf_) != len(vectorizer.vocabulary_):
            raise ValueError("The TF-IDF vocabulary and IDF weights have different dimensions")

        models: dict[str, dict[str, Any]] = {}
        for public_name, filename in MODEL_FILES.items():
            artifact_path = MODEL_DIR / filename
            if not artifact_path.is_file():
                raise FileNotFoundError(f"Missing trained model: {artifact_path}")
            estimator = joblib.load(artifact_path)
            if getattr(estimator, "n_features_in_", None) != len(vectorizer.vocabulary_):
                raise ValueError(f"{filename} does not match tfidf_vectorizer.pkl")
            if _as_list(estimator.classes_) != [0, 1]:
                raise ValueError(f"{filename} must be trained with classes [0, 1]")

            model_data: dict[str, Any] = {
                "type": (
                    "logistic" if public_name == "Logistic Regression"
                    else "linear" if public_name == "Linear SVM"
                    else "multinomial_nb"
                ),
                "classes": _as_list(estimator.classes_),
            }
            if public_name == "MultinomialNB":
                model_data["classLogPrior"] = _as_list(estimator.class_log_prior_)
                model_data["featureLogProb"] = _as_list(estimator.feature_log_prob_)
            else:
                model_data["coefficients"] = _as_list(estimator.coef_)[0]
                model_data["intercept"] = float(_as_list(estimator.intercept_)[0])
            models[public_name] = model_data

    payload = {
        "schemaVersion": 1,
        "modelSet": "taaghche-classifiers",
        "trainingSource": "Taaghche notebook artifacts",
        "sklearnVersionAtExport": sklearn.__version__,
        "preprocessing": {
            "normalization": "Persian character normalization, emoji/punctuation/digit removal, whitespace cleanup",
            "stopwords": PERSIAN_STOPWORDS,
        },
        "vectorizer": {
            "vocabulary": {term: int(index) for term, index in vectorizer.vocabulary_.items()},
            "idf": _as_list(vectorizer.idf_),
            "ngramRange": list(vectorizer.ngram_range),
            "lowercase": bool(vectorizer.lowercase),
            "tokenPattern": vectorizer.token_pattern,
            "norm": vectorizer.norm,
            "sublinearTf": bool(vectorizer.sublinear_tf),
        },
        "models": models,
    }

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return OUTPUT_PATH


if __name__ == "__main__":
    output = export_models()
    print(f"Exported {len(MODEL_FILES)} trained models to {output.relative_to(ROOT)}")
