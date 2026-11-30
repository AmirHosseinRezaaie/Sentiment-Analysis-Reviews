"""Compare browser-exported model predictions with the Python artifacts."""

from __future__ import annotations

import json
import re
import string
import unicodedata
import warnings
from pathlib import Path

import joblib
from sklearn.exceptions import InconsistentVersionWarning

from export_browser_models import PERSIAN_STOPWORDS

ROOT = Path(__file__).resolve().parents[1]
MODEL_DIR = ROOT / "models"
BUNDLE_PATH = ROOT / "frontend" / "public" / "models" / "sentiment-models.json"
STOPWORDS = set(PERSIAN_STOPWORDS)
SAMPLES = [
    "کیفیت این محصول عالی بود و از خریدم خیلی راضی هستم",
    "کیفیت این محصول بسیار ضعیف و خراب بود و اصلا راضی نیستم",
    "این کتاب را دوست داشتم و خواندنش لذت بخش بود",
    "بسته بندی دیر رسید و محصول خراب بود",
    "این محصول کیفیت مناسبی ندارد و خرید آن را پیشنهاد نمی‌کنم",
    "ارسال به موقع بود و بسته بندی خوب بود",
    "تجربه معمولی بود و نکته خاصی نداشت",
    "كیفیت عالی بود 😍 و از خریدم راضی هستم!",
    "کیفیت محصول افتضاح بود؛ اصلاً پیشنهاد نمی‌کنم.",
    "این کتاب ها واقعا عالی بودند و می خواهم دوباره بخوانمش",
]


def preprocess(text: str) -> str:
    text = unicodedata.normalize("NFKC", text)
    text = text.translate(str.maketrans({"ي": "ی", "ى": "ی", "ك": "ک", "ۀ": "ه", "ة": "ه"}))
    text = re.sub(r"(^|\s)(ن?می)\s+(?=[آ-ی])", lambda match: match.group(1) + match.group(2) + "\u200c", text)
    text = re.sub(r"([آ-ی])\s+(هایی|های|ها|ترین|تر)(?=\s|$)", lambda match: match.group(1) + "\u200c" + match.group(2), text)
    text = re.sub(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]+", " ", text)
    text = re.sub(f"[{re.escape(string.punctuation)}]", " ", text)
    text = re.sub(r"\d+", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return " ".join(token for token in text.split() if token not in STOPWORDS)


def main() -> None:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", InconsistentVersionWarning)
        vectorizer = joblib.load(MODEL_DIR / "tfidf_vectorizer.pkl")
        models = {
            "Logistic Regression": joblib.load(MODEL_DIR / "LogisticRegression_model.pkl"),
            "Linear SVM": joblib.load(MODEL_DIR / "LinearSVM_model.pkl"),
            "MultinomialNB": joblib.load(MODEL_DIR / "MultinomialNB_model.pkl"),
        }

    bundle = json.loads(BUNDLE_PATH.read_text(encoding="utf-8"))
    if set(bundle.get("models", {})) != set(models):
        raise ValueError("The exported browser bundle does not contain the expected trained models")
    rows = []
    for text in SAMPLES:
        processed = preprocess(text)
        features = vectorizer.transform([processed])
        for name, estimator in models.items():
            rows.append({
                "text": text,
                "model": name,
                "python_prediction": int(estimator.predict(features)[0]),
                "python_decision": float(estimator.decision_function(features)[0]) if hasattr(estimator, "decision_function") else None,
                "python_probability": float(estimator.predict_proba(features)[0][1]) if hasattr(estimator, "predict_proba") else None,
                "processed": processed,
                "feature_count": int(features.nnz),
            })

    output = ROOT / "frontend" / "tests" / "fixtures" / "python-reference.json"
    output.write_text(json.dumps({"samples": rows}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Wrote {len(rows)} Python reference predictions to {output.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
