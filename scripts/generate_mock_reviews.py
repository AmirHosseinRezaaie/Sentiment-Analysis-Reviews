"""Generate a reproducible, deliberately noisy synthetic review dataset."""

from __future__ import annotations

import argparse
import random
import sys
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

SOURCES = {
    "taaghche": (
        "https://taaghche.com/book/54131/%D8%B9%D8%A7%D8%AF%D8%AA-%D9%87%D8%A7%DB%8C-%D8%A7%D8%AA%D9%85%DB%8C",
        "https://taaghche.com/book/60844/%DA%A9%D8%A7%D8%B1-%D8%B9%D9%85%DB%8C%D9%82",
    ),
    "basalam": (
        "https://basalam.com/mrpalto/product/4326840",
        "https://basalam.com/smartland11/product/25322616",
        "https://basalam.com/taavonipegah/product/8887932",
    ),
}

COMMENTS = {
    "positive": [
        "کیفیت محصول عالی بود و خیلی زود به دستم رسید",
        "کتاب بسیار کاربردی و روان نوشته شده است",
        "از خریدم راضی هستم و پیشنهاد می‌کنم",
        "بسته بندی خوب بود و دقیقا مطابق توضیحات",
        "مطالب مفید و قابل استفاده در زندگی روزمره",
        "قیمت مناسب و کیفیت بهتر از انتظارم بود",
        "ارسال سریع بود ممنون از فروشنده",
        "این کتاب دید من را نسبت به عادت ها تغییر داد",
    ],
    "negative": [
        "کیفیت پایین بود و با عکس تفاوت داشت",
        "اصلا راضی نیستم ارسال خیلی دیر انجام شد",
        "متن کتاب تکراری و خسته کننده بود",
        "بسته بندی آسیب دیده به دستم رسید",
        "پشتیبانی پاسخگو نبود و مشکل حل نشد",
        "قیمت نسبت به کیفیت خیلی زیاد است",
        "محصول ناقص بود و یک قطعه کم داشت",
        "انتظار بیشتری داشتم تجربه خوبی نبود",
    ],
    "neutral": [
        "بد نبود معمولی بود و نکته خاصی نداشت",
        "کیفیت متوسط است نه خوب نه بد",
        "کتاب چند نکته مفید دارد ولی بعضی بخش ها طولانی است",
        "همان چیزی بود که انتظار داشتم",
    ],
}

CONTEXTS = (
    "برای استفاده روزانه خریدم", "بعد از چند روز استفاده نظرم را می‌نویسم",
    "تجربه من از این خرید", "برای هدیه تهیه کرده بودم", "در مقایسه با گزینه‌های دیگر",
    "با توجه به مبلغ پرداختی", "از نظر تجربه کاربری", "در سفارش دوم هم همین تجربه را داشتم",
    "برای کسی که تازه شروع کرده", "در مجموع این برداشت من بود", "هنوز جای بهتر شدن دارد",
    "با کمی دقت در جزئیات", "در زمان تحویل سفارش", "پس از مطالعه کامل کتاب",
    "برای خرید بعدی هم در نظر می‌گیرم", "این نظر بعد از مدتی استفاده است",
    "نسبت به خرید قبلی", "در شرایط معمولی استفاده", "با همه این توضیحات", "این فقط تجربه شخصی من است",
)


def build_dataset(count: int = 5000, seed: int = 20261129) -> pd.DataFrame:
    if count < 1:
        raise ValueError("count must be positive")

    rng = random.Random(seed)
    rows: list[dict[str, object]] = []
    for index in range(count):
        sentiment = rng.choices(("positive", "negative", "neutral"), (0.56, 0.29, 0.15))[0]
        source = rng.choice(tuple(SOURCES))
        source_url = rng.choice(SOURCES[source])
        comment = rng.choice(COMMENTS[sentiment])
        comment = f"{comment}؛ {rng.choice(CONTEXTS)}"
        stars = rng.choices(
            {"positive": (4, 5), "negative": (1, 2), "neutral": (3,)}[sentiment],
            k=1,
        )[0]
        noise = ""

        if rng.random() < 0.10:
            comment = rng.choice((comment.upper(), f"  {comment}   ", comment.replace(" ", "  "), f"{comment}!!!"))
            noise = "formatting"
        if rng.random() < 0.035:
            comment = comment.replace("کیفیت", "کیفط", 1) if "کیفیت" in comment else comment + " خخخ"
            noise = "typo_or_repetition"
        if rng.random() < 0.025:
            comment = ""
            noise = "missing_text"
        if rng.random() < 0.018:
            stars = rng.choice((0, 6, "نامشخص", "۵ ستاره", ""))
            noise = "invalid_rating"
        if rng.random() < 0.025:
            stars = 1 if sentiment == "positive" else 5
            noise = "rating_text_conflict"
        if rng.random() < 0.012:
            comment = comment + " �"
            noise = "encoding_artifact"

        row = {
            "review_id": f"mock-{index + 1:06d}",
            "source": source,
            "source_url": source_url,
            "name": rng.choice(("کاربر مهمان", "مریم", "علی", "رضا", "کاربر_ناشناس", "guest", "")),
            "date": (date(2024, 1, 1) + timedelta(days=rng.randrange(1000))).isoformat(),
            "stars": stars,
            "comment": comment,
            "sentiment": rng.choice((0, 1, "", "positive", "negative")) if rng.random() < 0.12 else "",
            "is_synthetic": True,
            "noise_type": noise,
        }
        rows.append(row)

        if index > 0 and rng.random() < 0.045:
            duplicate = row.copy()
            duplicate["review_id"] = f"mock-{count + len(rows):06d}"
            duplicate["noise_type"] = "duplicate"
            rows.append(duplicate)

    rng.shuffle(rows)
    return pd.DataFrame(rows)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Create synthetic noisy review data for pipeline testing")
    parser.add_argument("--count", type=int, default=5000)
    parser.add_argument("--seed", type=int, default=20261129)
    parser.add_argument("--output", type=Path, default=Path("data/mock/raw_reviews.csv"))
    args = parser.parse_args(argv)
    frame = build_dataset(args.count, args.seed)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(args.output, index=False, encoding="utf-8-sig")
    print(f"Generated {len(frame)} synthetic reviews at {args.output}")
    print("Synthetic records are explicitly marked and must not be presented as scraped customer reviews.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
