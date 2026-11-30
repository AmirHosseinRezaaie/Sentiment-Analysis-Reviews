const PERSIAN_CHARACTER_MAP = new Map([
  ['ي', 'ی'], ['ى', 'ی'], ['ك', 'ک'], ['ۀ', 'ه'], ['ة', 'ه'], ['ؤ', 'و'], ['إ', 'ا'], ['أ', 'ا'],
]);

const ASCII_PUNCTUATION = /[!"#$%&'()*+,\-./:;<=>?@[\\\]^_`{|}~]/g;
const EMOJI = /[\p{Extended_Pictographic}\uFE0E\uFE0F\u{1F1E6}-\u{1F1FF}]/gu;
const DIGITS = /[\p{N}]+/gu;
const TOKENS = /[\p{L}\p{N}_]{2,}/gu;

export function preprocessPersianText(value, preprocessing) {
  let text = String(value ?? '').normalize('NFKC');
  text = [...text].map((character) => PERSIAN_CHARACTER_MAP.get(character) ?? character).join('');
  text = text
    .replace(/(^|\s)(ن?می)\s+(?=\p{L})/gu, '$1$2\u200c')
    .replace(/(\p{L})\s+(هایی|های|ها|ترین|تر)(?=\s|$)/gu, '$1\u200c$2');
  text = text
    .replace(/[\u064B-\u065F\u0670\u0640]/gu, '')
    .replace(EMOJI, ' ')
    .replace(ASCII_PUNCTUATION, ' ')
    .replace(DIGITS, ' ')
    .replace(/\s+/gu, ' ')
    .trim();

  const stopwords = new Set(preprocessing?.stopwords ?? []);
  return text.split(' ').filter((token) => token && !stopwords.has(token)).join(' ');
}

function sigmoid(value) {
  if (value >= 0) return 1 / (1 + Math.exp(-value));
  const exp = Math.exp(value);
  return exp / (1 + exp);
}

function softmaxPair(first, second) {
  const max = Math.max(first, second);
  const firstExp = Math.exp(first - max);
  const secondExp = Math.exp(second - max);
  return secondExp / (firstExp + secondExp);
}

function vectorize(text, vectorizer) {
  const normalized = vectorizer.lowercase ? text.toLowerCase() : text;
  const tokens = normalized.match(TOKENS) ?? [];
  const terms = new Map();
  const [minN, maxN] = vectorizer.ngramRange;

  for (let size = minN; size <= maxN; size += 1) {
    for (let index = 0; index <= tokens.length - size; index += 1) {
      const term = tokens.slice(index, index + size).join(' ');
      const featureIndex = vectorizer.vocabulary[term];
      if (featureIndex !== undefined) terms.set(featureIndex, (terms.get(featureIndex) ?? 0) + 1);
    }
  }

  let squaredNorm = 0;
  const weightedTerms = [];
  for (const [index, count] of terms) {
    const termFrequency = vectorizer.sublinearTf ? 1 + Math.log(count) : count;
    const weight = termFrequency * vectorizer.idf[index];
    weightedTerms.push([index, weight]);
    squaredNorm += weight * weight;
  }

  if (vectorizer.norm === 'l2' && squaredNorm > 0) {
    const norm = Math.sqrt(squaredNorm);
    for (let index = 0; index < weightedTerms.length; index += 1) {
      weightedTerms[index][1] /= norm;
    }
  }

  return weightedTerms;
}

function scoreModel(model, features) {
  if (model.type === 'multinomial_nb') {
    let negative = model.classLogPrior[0];
    let positive = model.classLogPrior[1];
    for (const [index, value] of features) {
      negative += value * model.featureLogProb[0][index];
      positive += value * model.featureLogProb[1][index];
    }
    return { decision: positive - negative, confidence: softmaxPair(negative, positive) };
  }

  let decision = model.intercept;
  for (const [index, value] of features) decision += value * model.coefficients[index];

  return {
    decision,
    confidence: model.type === 'logistic' ? sigmoid(decision) : null,
  };
}

export function predictSentiment({ text, model, bundle }) {
  if (!String(text ?? '').trim()) return null;
  if (!bundle || bundle.schemaVersion !== 1) throw new Error('مدل پیش‌بینی در دسترس نیست.');

  const modelData = bundle.models?.[model];
  if (!modelData) throw new Error('مدل انتخاب‌شده در بسته مدل وجود ندارد.');

  const processedText = preprocessPersianText(text, bundle.preprocessing);
  const features = vectorize(processedText, bundle.vectorizer);
  if (features.length === 0) {
    return {
      sentiment: null,
      noSignal: true,
      confidence: null,
      decisionScore: null,
      featureCount: 0,
      reason: 'واژه‌ای از متن واردشده در واژگان مدل آموزش‌دیده پیدا نشد؛ برای این متن پیش‌بینی معتبری نداریم.',
    };
  }

  const { decision, confidence } = scoreModel(modelData, features);
  const positive = decision >= 0;
  const modelLabel = model;

  return {
    sentiment: positive ? 'مثبت' : 'منفی',
    noSignal: false,
    confidence: confidence === null ? null : Math.round(confidence * 100),
    decisionScore: decision,
    featureCount: features.length,
    model: modelLabel,
    reason: confidence === null
      ? `مدل ${modelLabel} با ${features.length} ویژگی شناخته‌شده، امتیاز تصمیم ${decision.toFixed(3)} را محاسبه کرد.`
      : `مدل ${modelLabel} با ${features.length} ویژگی شناخته‌شده، احتمال کلاس مثبت را ${Math.round(confidence * 100)}٪ برآورد کرد.`,
  };
}
