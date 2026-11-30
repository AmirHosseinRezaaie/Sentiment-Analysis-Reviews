import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { predictSentiment, preprocessPersianText } from '../app/sentiment-predictor.mjs';

const bundle = JSON.parse(readFileSync(new URL('../public/models/sentiment-models.json', import.meta.url), 'utf8'));
const pythonReference = JSON.parse(readFileSync(new URL('./fixtures/python-reference.json', import.meta.url), 'utf8'));

test('returns null for an empty review', () => {
  assert.equal(predictSentiment({ text: '   ', model: 'MultinomialNB', bundle }), null);
});

test('does not invent a sentiment when the text has no trained vocabulary', () => {
  const result = predictSentiment({ text: 'zxqv quorpl blarg', model: 'MultinomialNB', bundle });
  assert.equal(result.noSignal, true);
  assert.equal(result.sentiment, null);
  assert.equal(result.confidence, null);
});

test('normalizes Persian and removes the training stopwords', () => {
  const result = preprocessPersianText('كیفیت عالی بود و از خریدم راضی هستم!', bundle.preprocessing);
  assert.equal(result, 'کیفیت عالی خریدم راضی هستم');
});

test('preserves Persian verb and plural affixes during normalization', () => {
  const result = preprocessPersianText('این کتاب ها را می خواهم', bundle.preprocessing);
  assert.equal(result, 'کتاب‌ها می‌خواهم');
});

test('reproduces Python predictions, TF-IDF features and model scores', () => {
  for (const sample of pythonReference.samples) {
    const result = predictSentiment({ text: sample.text, model: sample.model, bundle });
    assert.equal(result.sentiment, sample.python_prediction === 1 ? 'مثبت' : 'منفی', `${sample.model}: ${sample.text}`);
    assert.equal(result.featureCount, sample.feature_count, `${sample.model}: feature count`);
    if (sample.python_decision !== null) {
      assert.ok(Math.abs(result.decisionScore - sample.python_decision) < 1e-8, `${sample.model}: decision score`);
    }
    if (sample.python_probability !== null) {
      assert.ok(Math.abs(result.confidence / 100 - sample.python_probability) < 0.01, `${sample.model}: class probability`);
    }
  }
});

test('does not label the Linear SVM decision score as a probability', () => {
  const result = predictSentiment({
    text: 'کیفیت این محصول عالی بود و از خریدم خیلی راضی هستم',
    model: 'Linear SVM',
    bundle,
  });
  assert.equal(result.sentiment, 'مثبت');
  assert.equal(result.confidence, null);
  assert.ok(Number.isFinite(result.decisionScore));
});

test('rejects unknown model names instead of silently substituting another model', () => {
  assert.throws(
    () => predictSentiment({ text: 'نظر آزمایشی', model: 'RandomForest', bundle }),
    /مدل انتخاب‌شده/,
  );
});
