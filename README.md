<div align="center">

# Sentiment Analysis Reviews

### از یک نظر تا یک تصمیم؛ آزمایشگاه تعاملی تحلیل احساسات

روایتی بصری از مسیر استخراج دیدگاه کاربران، پردازش زبان طبیعی، ساخت ویژگی، آموزش مدل‌های یادگیری ماشین و ارزیابی آن‌ها.

[مشاهده آزمایشگاه آنلاین](https://amirhosseinrezaaie.github.io/Sentiment-Analysis-Reviews/)

![Next.js](https://img.shields.io/badge/Next.js-15-black?logo=nextdotjs)
![React](https://img.shields.io/badge/React-19-149eca?logo=react)
![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python)
![scikit-learn](https://img.shields.io/badge/scikit--learn-ML-F7931E?logo=scikitlearn)
![GitHub Pages](https://img.shields.io/badge/Deploy-GitHub%20Pages-222?logo=github)

</div>

---

## تجربه پروژه

این پروژه بررسی می‌کند که چطور می‌توان از دیدگاه‌های پراکنده کاربران، داده‌ای ساختاریافته تولید کرد و با کمک مدل‌های یادگیری ماشین احساس مثبت یا منفی متن را تشخیص داد.

رابط تعاملی پروژه، این مسیر را به هفت ایستگاه تبدیل می‌کند. با اسکرول صفحه، هر مرحله همراه با یک نمایش بصری توضیح داده می‌شود و در پایان می‌توان تنظیمات آزمایشی را تغییر داد و یک متن دلخواه وارد کرد.

**[ورود به آزمایشگاه تحلیل احساسات](https://amirhosseinrezaaie.github.io/Sentiment-Analysis-Reviews/)**

## مسیر تحلیل

| مرحله | کار انجام‌شده | فناوری‌ها و خروجی |
|---|---|---|
| ۱. Web Scraping | استخراج دیدگاه‌ها از صفحات وب | Python، Selenium، BeautifulSoup، CSV |
| ۲. Dataset & Labels | اتصال متن نظر به امتیاز و برچسب احساس | متن، ستاره، کلاس مثبت/منفی |
| ۳. NLP | نرمال‌سازی، پاک‌سازی، توکن‌سازی و حذف توقف‌واژه‌ها | Hazm، Regex |
| ۴. Feature Engineering | تبدیل متن به ویژگی‌های عددی | TF-IDF، Unigram و Bigram |
| ۵. Machine Learning | آموزش و مقایسه طبقه‌بندها | MultinomialNB، Logistic Regression، Linear SVM |
| ۶. Evaluation | سنجش کیفیت پیش‌بینی | Accuracy، Precision، Recall، F1، Confusion Matrix |
| ۷. Playground | پیش‌بینی تعاملی متن با مدل‌های آموزش‌دیده | رابط Next.js و پارامترهای صادرشده scikit-learn |

## پیش‌نمایش معماری

```mermaid
flowchart TD
    A[Basalam / Taaghche / Trustpilot / Digikala] --> B[Web Scraping]
    B --> C[Raw Reviews + Stars]
    C --> D[Cleaning & Labeling]
    D --> E[Persian NLP / Hazm]
    E --> F[TF-IDF Features]
    F --> G[Train / Test Split]
    G --> H[SMOTE on training data]
    H --> I[Naive Bayes]
    H --> J[Logistic Regression]
    H --> K[Linear SVM]
    I --> L[Evaluation]
    J --> L
    K --> L
    L --> M[Metrics & Reports]
```

## ساختار مخزن

```text
SentimentProject/
├── app/                         # نقطه ورود خط فرمان
├── src/sentiment_analysis/
│   ├── scraping/                 # scraperها و مدیر استخراج
│   └── preprocessing/            # کدهای پیش‌پردازش
├── notebooks/experiments/        # آزمایش‌های Basalam، Taaghche و Trustpilot
├── data/                         # داده خام و پاک‌سازی‌شده
├── models/                       # مدل‌ها، TF-IDF و مقایسه نتایج
├── figures/                      # نمودارها و ماتریس‌های درهم‌ریختگی
├── files/                        # داده‌های جانبی و مجموعه‌های آزمون
├── reports/                      # گزارش‌های پروژه
├── frontend/                     # رابط تعاملی Next.js
└── .github/workflows/            # ساخت و انتشار خودکار GitHub Pages
```

## داده‌ها و مدل‌ها

نوت‌بوک‌های آزمایش موجود شامل پاک‌سازی متن، آماده‌سازی داده، TF-IDF با حداکثر ۱۰٬۰۰۰ ویژگی و بازه n-gram برابر (۱، ۲)، تقسیم آموزش/آزمون با نسبت ۸۰/۲۰ و `random_state=42` هستند. در شاخه‌های آزمایشی، SMOTE روی داده آموزش اعمال شده است.

مدل‌های ذخیره‌شده و مقایسه‌شده در آزمایش‌ها:

- **Multinomial Naive Bayes**
- **Logistic Regression** با `class_weight='balanced'`
- **Linear SVM** با `class_weight='balanced'`

### اعداد ثبت‌شده در فایل مقایسه

مقادیر زیر مستقیماً از `models/model_comparison.csv` خوانده شده‌اند:

| مدل | Accuracy | Precision کلاس مثبت | Recall کلاس مثبت | F1 کلاس مثبت |
|---|---:|---:|---:|---:|
| MultinomialNB | 65.79% | 100.00% | 64.86% | 78.69% |
| Logistic Regression | 66.84% | 99.19% | 66.49% | 79.61% |
| Linear SVM | 66.84% | 99.19% | 66.49% | 79.61% |

این اعداد خروجی تاریخی یک آزمایش هستند و معیار عملکرد تضمین‌شده یا نتیجه نهایی پروژه محسوب نمی‌شوند. گزارش PDF موجود اعداد دیگری دارد؛ پیش از نتیجه‌گیری باید منبع داده، تقسیم‌بندی و تنظیمات ارزیابی همه مدل‌ها یکسان و دوباره اجرا شوند.

**Trustpilot data status:** The legacy 1,200-row exports contained no valid star ratings (`stars=0` in every row). They are preserved under `data/trustpilot/quarantine/legacy-2025/` and must not be used for training. The active `cleaned_reviews.csv` is intentionally empty until a verified re-scrape is available.

### ممیزی سلامت Datasetها

برای بررسی امتیازها، برچسب‌ها، مقدارهای خالی، ردیف‌های تکراری، متن‌های تکراری و خطاهای encoding اجرا کنید:

```bash
python scripts/audit_datasets.py
```

گزارش‌های `reports/data_integrity/dataset_health.md` و `dataset_health.json` برای هر فایل CSV به‌روزرسانی می‌شوند. ممیزی فقط‌خواندنی است؛ متن‌های تکراری را خودکار حذف نمی‌کند، چون ممکن است دو کاربر مستقل نظر یکسانی نوشته باشند.

در برچسب‌گذاری دودویی، امتیازهای ۱ و ۲ منفی (`0`) و امتیازهای ۴ و ۵ مثبت (`1`) هستند. امتیاز ۳ خنثی است و از آموزش دودویی کنار گذاشته می‌شود. امتیاز نامعتبر یا ناموجود باید `unknown` باقی بماند و هرگز به صفر تبدیل نشود.

## اجرای بخش پایتون

Python 3.10 یا جدیدتر پیشنهاد می‌شود.

```bash
python -m venv .venv

# Windows
.venv\Scripts\activate

# Linux / macOS
source .venv/bin/activate

pip install -r requirements-core.txt
```

برای پردازش فارسی و scraping، وابستگی‌های مربوط را نیز نصب کنید:

```bash
pip install -r requirements-persian.txt
pip install -r requirements-scraping.txt
```

نمای کلی فرمان‌ها:

```bash
python -m app.main overview
python -m app.main notebook basalam
python -m app.main notebook taaghche
python -m app.main notebook trustpilot
```

استخراج دیدگاه از URL:

```bash
# لینک را در همان فرمان وارد کن
python -m app.main scrape-url "https://basalam.com/..." --headless
python -m app.main scrape-url "https://taaghche.com/book/..." --headless
python -m app.main scrape-url "https://www.trustpilot.com/review/example.com" --headless
python -m app.main scrape-url "https://www.digikala.com/product/dkp-21660239/" --headless

# یا فرمان را بدون URL اجرا کن تا لینک را تعاملی بپرسد
python -m app.main scrape-url
```

منیجر به‌صورت خودکار دامنه را تشخیص می‌دهد و scraper مناسب را اجرا می‌کند. لینک‌های باسلام و طاقچه باید به صفحه محصول/کتاب برسند؛ برای Trustpilot باید لینک صفحه نظرات شرکت با الگوی `/review/<company-domain>` وارد شود (Trustpilot صفحه نظر محصول فروشگاهی نیست) و دیجی‌کالا باید شامل شناسه محصول `dkp-<id>` باشد. اگر `--output` مشخص نشود، فایل هر لینک در مسیر مجزای `data/<site>/products/` یا `data/trustpilot/companies/` ذخیره می‌شود تا استخراج محصول جدید، خروجی محصول قبلی را بازنویسی نکند. مسیر دقیق فایل بعد از اتمام چاپ می‌شود.

برای کنترل تعداد رکوردها یا مسیر خروجی می‌توانید از گزینه‌های مشترک استفاده کنید:

```bash
python -m app.main scrape-url "https://basalam.com/..." --headless --max-reviews 2000 --output data/basalam/reviews.csv
python -m app.main scrape-url "https://taaghche.com/book/..." --headless --max-reviews 2000
python -m app.main scrape-url "https://www.trustpilot.com/review/example.com" --headless --max-reviews 1200
python -m app.main scrape-url "https://www.digikala.com/product/dkp-21660239/" --headless --max-reviews 370
```

### استخراج گروهی از CSV

برای واردکردن لینک‌های چند سایت، فایل نمونه `data/input/review_urls.example.csv` را کپی کنید و لینک‌ها را در ستون واحد `url` قرار دهید. هر ردیف فقط یک لینک دارد؛ لازم نیست سایت را مشخص کنید یا ستون جداگانه‌ای برای نام سایت بسازید. مدیر از روی دامنه، یکی از سایت‌های Basalam، Taaghche، Trustpilot یا Digikala را تشخیص می‌دهد. لینک‌ها باید مستقیم به صفحه محصول/کتاب یا صفحه نظرات شرکت Trustpilot برسند. فایل با UTF-8 و UTF-8 BOM خوانده می‌شود.

برای بررسی لینک‌ها و مشاهده سایت تشخیص‌داده‌شده، بدون شروع استخراج، از حالت بررسی ورودی استفاده کنید:

```bash
python -m app.main scrape-url --input-csv data/input/review_urls.csv --classify-only
```

این دستور برای هر ردیف سایت تشخیص‌داده‌شده یا علت نامعتبر بودن لینک را نمایش می‌دهد و در پایان تعداد لینک‌های معتبر هر سایت را گزارش می‌کند. در این مرحله هیچ مرورگری باز نمی‌شود و هیچ scraperی اجرا نمی‌شود.

```bash
python -m app.main scrape-url --input-csv data/input/review_urls.csv
```

در حالت گروهی Chrome به‌صورت headless اجرا می‌شود. برای مشاهده مرورگر از `--show-browser` استفاده کنید. خروجی هر لینک در فایل CSV جداگانه زیر `data/batch_reviews/` قرار می‌گیرد. علاوه بر آن، دو دیتاست تجمیعی `reviews_fa.csv` و `reviews_en.csv` در همان پوشه ساخته می‌شوند؛ زبان با مقایسه تعداد حروف فارسی و لاتین در متن نظر تعیین می‌شود و متن‌های خالی/بدون حروف فارسی یا لاتین وارد این دو فایل نمی‌شوند. این روش تشخیص مبتنی بر خط است و برای متن عربی یا نظرهای ترکیبی ممکن است به بازبینی نیاز داشته باشد. وضعیت کامل صف، شمارنده‌های کل/فارسی/انگلیسی و نتیجه هر لینک به‌صورت اتمیک در `data/batch_reviews/batch_state.json` ذخیره می‌شود و لاگ چرخشی در `logs/review_scraper_manager.log` قرار می‌گیرد. لینک‌های موفق در اجرای بعدی رد می‌شوند، لینک‌های ناموفق دوباره تلاش می‌شوند و خطای هر لینک مانع ادامه صف نمی‌شود. با `Ctrl+C` وضعیت ذخیره می‌شود؛ اجرای دوباره همان فرمان، کار را از لینک‌های باقی‌مانده ادامه می‌دهد.

گزینه‌های مفید برای اجرای طولانی روی Linux یا داخل tmux:

```bash
python -m app.main scrape-url --input-csv data/input/review_urls.csv --delay 3 --verbose
# اجرای دوباره همین فرمان برای ادامه کار پس از قطع اتصال یا restart
```

`--delay` فاصله بین لینک‌ها بر حسب ثانیه است. مسیرهای خروجی، state و log را می‌توان با `--output-dir`، `--state-file` و `--log-file` تغییر داد. فایل state با JSON و ذخیره اتمیک نگهداری می‌شود؛ فایل‌های state قدیمی CSV نیز برای مهاجرت خوانده می‌شوند. گزینه `--state-checkpoint-interval` تعداد لینک‌های بین ذخیره کامل state را تعیین می‌کند (پیش‌فرض ۱۰۰)؛ فایل خروجی هر لینک بلافاصله ذخیره می‌شود و در شروع مجدد، لینک‌های کامل از روی فایل‌های خروجی معتبر بازیابی می‌شوند. یک قفل سیستمی مانع اجرای هم‌زمان دو مدیر روی یک state می‌شود و پس از خروج ناگهانی فرایند به‌طور خودکار آزاد خواهد شد. فایل‌های تجمیعی در شروع مجدد از خروجی‌های موفق بازسازی می‌شوند تا نوشتن ناقص ناشی از قطع ناگهانی ترمیم شود. با `--no-retry-failed` لینک‌هایی که قبلاً ناموفق شده‌اند نیز تا زمان پاک‌کردن/تغییر فایل state رد می‌شوند. اجرای مجدد برای ادامه باید از همان فایل CSV و همان مسیر state استفاده کند.

اسکرپرهای Basalam، Digikala و Taaghche از endpointهای عمومی و فقط‌خواندنی JSON استفاده می‌کنند؛ صفحه‌بندی هر سایت با پارامترها و metadata همان سرویس انجام می‌شود و به Chrome وابسته نیست. Trustpilot همچنان از صفحهٔ عمومی شرکت، کارت‌های review و لینک صفحهٔ بعد استفاده می‌کند و برای آن Chrome/ChromeDriver سازگار لازم است. درخواست‌های API timeout و retry محدود دارند؛ محدودیت دسترسی یا پاسخ 4xx دور زده نمی‌شود. برای اجرای نامحدود، `--max-reviews` را حذف کنید.

گزارش ممیزی زنده و محدودیت‌های دسترسی هر چهار سایت در `docs/scraping/SCRAPER_AUDIT_2026-12-11.md` ثبت شده است. در بررسی ۱۱ دسامبر ۲۰۲۶، استخراج کامل نمونهٔ دیجی‌کالا با ۳۷۰ دیدگاه در ۱۹ صفحه تأیید شد؛ Trustpilot به دلیل پاسخ 403 در بررسی عمومی و ناسازگاری نسخهٔ ChromeDriver در محیط توسعه، هنوز به اجرای زندهٔ موفق نیاز دارد.

در طول استخراج، پیشرفت در فایل جداگانه‌ای با پسوند `partial.csv` ذخیره می‌شود. اگر بارگذاری ناقص یا با خطا متوقف شود، فایل نهایی قبلی دست‌نخورده می‌ماند و checkpoint برای بررسی یا بازیابی باقی می‌ماند. فایل partial را به‌عنوان دیتاست کامل وارد آموزش نکنید.

اجرای scraperها به Chrome و ChromeDriver سازگار نیاز دارد. ساختار HTML وب‌سایت‌ها ممکن است تغییر کند و selectorهای استخراج باید متناسب با آن به‌روزرسانی شوند.

برای سنجش سرعت بازسازی CSVهای تجمیعی با داده مصنوعی، اسکریپت زیر را اجرا کنید. این benchmark به سایت‌ها وصل نمی‌شود و فایل‌های آزمایشی را در پوشه موقت می‌سازد:

```bash
python scripts/benchmark_scraper_manager.py --urls 20 --reviews-per-url 1000
```

در اجرای مرجع توسعه، بازسازی ۲۰٬۰۰۰ نظر (۱۰٬۰۰۰ فارسی و ۱۰٬۰۰۰ انگلیسی) حدود ۰٫۲۴ ثانیه و نزدیک به ۸۴٬۰۰۰ ردیف در ثانیه زمان برد. نتیجه با سخت‌افزار و نسخه Python تغییر می‌کند.

اگر Selenium نتوانست ChromeDriver سازگار را دریافت کند، مسیر فایل اجرایی درایور را در متغیر محیطی `CHROMEDRIVER_PATH` قرار دهید. نسخه ChromeDriver باید با نسخه Chrome نصب‌شده سازگار باشد؛ درایور قدیمی مشکل را حل نمی‌کند.

```powershell
$env:CHROMEDRIVER_PATH = "C:\tools\chromedriver.exe"
python -m app.main scrape-url "https://taaghche.com/book/54131/..." --headless
```

### دیتاست آزمایشی و استانداردسازی

برای آزمایش پایپ‌لاین بدون نسبت‌دادن داده ساختگی به کاربران واقعی، یک مجموعه مصنوعی چند هزار ردیفی بسازید. این مجموعه شامل متن ناقص، امتیاز نامعتبر، غلط تایپی، نویز encoding، برچسب متناقض و ردیف تکراری است و تمام ردیف‌ها با `is_synthetic=true` مشخص می‌شوند.

```bash
python scripts/generate_mock_reviews.py --count 5000 --seed 20261129
python scripts/standardize_datasets.py --include-synthetic
```

استانداردسازی، نام ستون‌های فارسی و انگلیسی را به schema مشترک تبدیل می‌کند، حروف عربی/فارسی و فاصله‌ها را یکدست می‌کند و برچسب احساس را فقط از امتیاز معتبر می‌سازد (۱ و ۲ منفی، ۴ و ۵ مثبت). امتیاز خنثی، امتیاز نامعتبر، متن خالی، نویز encoding و متن تکراری علامت می‌خورند و از فایل آموزش کنار گذاشته می‌شوند. هیچ ردیفی بی‌ردپا حذف نمی‌شود.

- `data/standardized/standardized_reviews.csv`: تمام ردیف‌های استانداردشده همراه با پرچم‌های کیفیت
- `data/standardized/training_reviews.csv`: فقط ردیف‌های مناسب آموزش دودویی
- `data/standardized/quarantine_reviews.csv`: ردیف‌هایی که نیاز به بررسی دارند
- `data/standardized/standardization_report.json`: آمار ورودی، خروجی و توزیع برچسب‌ها

برای استانداردسازی داده‌های خام واقعی بدون مجموعه مصنوعی، گزینه `--include-synthetic` را حذف کنید. فایل‌های داخل `quarantine/` و خروجی‌های قبلاً پاک‌سازی‌شده به‌عنوان ورودی خام دوباره وارد نمی‌شوند.

## اجرای رابط کاربری

```bash
cd frontend
npm ci
npm run dev
```

برای ساخت نسخه static:

```bash
npm run build
```

خروجی قابل انتشار در `frontend/out/` ساخته می‌شود. رابط برای GitHub Pages پیکربندی شده است.

### وضعیت آزمایشگاه تعاملی

Playground اکنون از مدل‌های آموزش‌دیده `LogisticRegression_model.pkl`، `LinearSVM_model.pkl` و `MultinomialNB_model.pkl` به همراه `tfidf_vectorizer.pkl` استفاده می‌کند. برای سازگاری با GitHub Pages و خروجی static، اسکریپت `scripts/export_browser_models.py` ضرایب مدل، واژگان و وزن‌های TF-IDF را به `frontend/public/models/sentiment-models.json` صادر می‌کند؛ پیش‌بینی در مرورگر با همان پارامترهای عددی انجام می‌شود و نیازی به اجرای Python یا API جداگانه ندارد.

پس از جایگزین‌کردن فایل‌های مدل یا بردارساز، خروجی مرورگر را دوباره بسازید:

```bash
python scripts/export_browser_models.py
```

آزمایش تطبیق خروجی مرورگر با پیش‌بینی مستقیم scikit-learn:

```bash
python scripts/check_browser_inference.py
cd frontend
npm test
npm run build
```

فقط سه الگوریتم واقعاً آموزش‌دیده در انتخابگر نمایش داده می‌شوند. Linear SVM امتیاز تصمیم دارد و احتمال کالیبره‌شده تولید نمی‌کند؛ برای همین رابط آن را به‌عنوان درصد اطمینان نمایش نمی‌دهد. اگر متن هیچ ویژگی شناخته‌شده‌ای نداشته باشد، نتیجه‌ای حدس زده نمی‌شود. کیفیت مدل‌های ذخیره‌شده همچنان تابع داده و ارزیابی زمان آموزش است و اتصال واقعی به‌تنهایی دقت آن‌ها را افزایش نمی‌دهد.

## انتشار خودکار

Workflow در `.github/workflows/deploy-pages.yml` با هر push مرتبط به شاخه `main` اجرا می‌شود، وابستگی‌های فرانت‌اند را نصب می‌کند، خروجی static را می‌سازد و آن را روی GitHub Pages منتشر می‌کند.

در تنظیمات مخزن GitHub، بخش **Settings → Pages → Build and deployment** باید روی **GitHub Actions** قرار بگیرد. پس از موفقیت اولین اجرای workflow، نشانی سایت در بخش Pages و خروجی مرحله Deploy نمایش داده می‌شود.

## نقشه راه

- [x] یکپارچه‌سازی scraperهای Basalam، Taaghche و Trustpilot
- [x] ثبت آزمایش‌های NLP و مدل‌های کلاسیک در نوت‌بوک‌ها
- [x] رابط داستان‌محور و اسکرولی برای نمایش مراحل پروژه
- [x] نمونه اولیه آزمایشگاه تعاملی در فرانت‌اند
- [ ] یکسان‌سازی schema و برچسب‌گذاری داده‌ها
- [ ] ساخت Pipeline قابل بازتولید برای آموزش و ارزیابی
- [x] اتصال Playground به مدل‌های آموزش‌دیده و پیش‌بینی با پارامترهای واقعی
- [ ] ارائه API مستقل برای پیش‌بینی سمت سرور (در صورت نیاز به توسعه سرویس)
- [ ] اعتبارسنجی مجدد مدل‌ها و ثبت نسخه داده و مدل

### Re-scraping Trustpilot safely

The shared scraper supports current and legacy review-card markup, requires at least 95% valid star-rating coverage by default, and writes output atomically. It preserves existing output if Trustpilot blocks the request, no reviews are found, or rating coverage is too low.

```bash
python -m app.main scrape-url "https://www.trustpilot.com/review/www.fashionnova.com" --headless --max-reviews 1200 --minimum-rating-coverage 0.95
```

Trustpilot may deny automated access. The scraper detects an explicit bot-block response and stops; do not attempt to bypass the site's access controls. Use an approved access method or contact Trustpilot support before collecting a replacement dataset.

---

<div align="center">

ساخته‌شده برای تبدیل داده‌های متنی به بینش قابل استفاده.

**Sentiment Analysis Reviews**

</div>
