"""Normalize heterogeneous review exports into a validated common schema."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable
from pathlib import Path
from typing import Any

import pandas as pd

from .labels import normalize_rating, sentiment_from_rating

ALIASES = {
    "review_id": ("review_id", "id"),
    "source": ("source", "website", "platform"),
    "source_url": ("source_url", "url", "product_url"),
    "name": ("name", "نام کاربر", "user", "username"),
    "date": ("date", "تاریخ", "created_at"),
    "stars": ("stars", "rating", "امتیاز"),
    "comment": ("comment", "متن نظر", "text", "review"),
    "is_synthetic": ("is_synthetic", "synthetic"),
}


def normalize_persian_text(value: Any) -> str:
    """Normalize Persian/Arabic letter variants, Unicode and whitespace."""
    if value is None or pd.isna(value):
        return ""
    text = unicodedata.normalize("NFKC", str(value))
    text = text.translate(str.maketrans({"ي": "ی", "ى": "ی", "ك": "ک", "ـ": ""}))
    text = re.sub(r"[\u064b-\u065f\u0670\u0640]", "", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def _column(frame: pd.DataFrame, aliases: tuple[str, ...]) -> pd.Series:
    values = pd.Series([None] * len(frame), index=frame.index, dtype="object")
    for name in aliases:
        if name in frame.columns:
            candidate = frame[name]
            missing = values.isna() | values.astype(str).str.strip().eq("")
            values = values.where(~missing, candidate)
    return values


def standardize_frame(frame: pd.DataFrame, *, source_hint: str = "unknown") -> pd.DataFrame:
    """Return all rows with quality flags; no source row is silently discarded."""
    result = pd.DataFrame(index=frame.index)
    for target, aliases in ALIASES.items():
        result[target] = _column(frame, aliases)

    result["source"] = result["source"].fillna(source_hint).astype(str).str.strip().replace("", source_hint)
    result["review_id"] = result["review_id"].fillna("").astype(str).str.strip()
    result["name"] = result["name"].map(normalize_persian_text)
    result["date"] = result["date"].map(normalize_persian_text)
    result["comment"] = result["comment"].map(normalize_persian_text)
    result["stars"] = result["stars"].map(normalize_rating).astype("Int64")
    result["sentiment"] = result["stars"].map(sentiment_from_rating).astype("Int64")
    result["is_synthetic"] = result["is_synthetic"].map(
        lambda value: str(value).strip().casefold() in {"true", "1", "yes"}
    )
    result["source_url"] = result["source_url"].fillna("").astype(str).str.strip()

    normalized_keys = (
        result["source"].str.casefold()
        + "|"
        + result["source_url"].str.casefold()
        + "|"
        + result["comment"].str.casefold().str.replace(r"\s+", " ", regex=True)
    )
    duplicate_mask = normalized_keys.ne("") & normalized_keys.duplicated(keep="first")
    result["is_duplicate"] = duplicate_mask
    result["quality_issues"] = ""

    for mask, issue in (
        (result["comment"].eq(""), "missing_text"),
        (result["stars"].isna(), "invalid_or_missing_rating"),
        (result["stars"].eq(3).fillna(False), "neutral_rating"),
        (result["is_duplicate"], "duplicate_text"),
        (result["comment"].str.contains("\ufffd", regex=False), "encoding_artifact"),
    ):
        result.loc[mask, "quality_issues"] = result.loc[mask, "quality_issues"].map(
            lambda current: f"{current};{issue}".strip(";")
        )

    result["is_usable_for_training"] = (
        result["comment"].ne("")
        & result["stars"].isin((1, 2, 4, 5))
        & ~result["is_duplicate"]
        & ~result["comment"].str.contains("\ufffd", regex=False)
    )
    result["comment_length"] = result["comment"].str.len()
    result["processed_comment"] = result["comment"].str.casefold()
    result["label_source"] = "derived_from_rating"
    return result.reset_index(drop=True)


def standardize_files(paths: Iterable[Path]) -> pd.DataFrame:
    frames = []
    for path in paths:
        frame = pd.read_csv(path, encoding="utf-8-sig", dtype=str, keep_default_na=False)
        hint = path.parts[1] if len(path.parts) > 1 else "unknown"
        standardized = standardize_frame(frame, source_hint=hint)
        standardized["input_file"] = path.as_posix()
        frames.append(standardized)
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()
