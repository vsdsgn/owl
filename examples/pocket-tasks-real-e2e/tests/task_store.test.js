'use strict';

const test = require('node:test');
const assert = require('node:assert');
const fs = require('node:fs');
const path = require('node:path');
const { createTaskStore } = require('../src/task_store.js');

const ROOT = path.join(__dirname, '..');

function memoryStorage() {
  const data = new Map();
  return {
    writes: 0,
    failWrites: false,
    getItem(key) {
      return data.has(key) ? data.get(key) : null;
    },
    setItem(key, value) {
      if (this.failWrites) {
        const error = new Error('Quota exceeded');
        error.name = 'QuotaExceededError';
        throw error;
      }
      this.writes += 1;
      data.set(key, String(value));
    },
  };
}

function sequenceUuid(prefix = 'id') {
  let count = 0;
  return () => `${prefix}-${++count}`;
}

test('IDs are generated once and persist across store instances', () => {
  const storage = memoryStorage();
  const store = createTaskStore(storage, sequenceUuid());
  const task = store.add('Buy milk');

  const reloaded = createTaskStore(storage, () => {
    throw new Error('uuid should not be called on reload');
  });
  assert.deepStrictEqual(reloaded.list(), [{ id: task.id, title: 'Buy milk', completed: false }]);

  const completed = reloaded.complete(task.id);
  assert.strictEqual(completed.id, task.id);
});

test('duplicate IDs are rejected without altering the original task', () => {
  const storage = memoryStorage();
  const store = createTaskStore(storage, () => 'fixed-id');
  store.add('Original');

  assert.throws(() => store.add('Duplicate'), /Duplicate task ID/);
  assert.deepStrictEqual(store.list(), [{ id: 'fixed-id', title: 'Original', completed: false }]);
});

test('complete is idempotent and does not rewrite storage on repeat calls', () => {
  const storage = memoryStorage();
  const store = createTaskStore(storage, sequenceUuid());
  const task = store.add('Write tests');

  const first = store.complete(task.id);
  const writesAfterFirst = storage.writes;
  const second = store.complete(task.id);

  assert.strictEqual(first.completed, true);
  assert.deepStrictEqual(second, first);
  assert.strictEqual(storage.writes, writesAfterFirst);
  assert.strictEqual(store.list().length, 1);
});

test('complete rejects unknown IDs', () => {
  const store = createTaskStore(memoryStorage(), sequenceUuid());
  assert.throws(() => store.complete('missing'), /Task not found/);
});

test('empty titles are rejected', () => {
  const store = createTaskStore(memoryStorage(), sequenceUuid());
  assert.throws(() => store.add('   '), /Task title is required/);
  assert.deepStrictEqual(store.list(), []);
});

test('quota failure on add rolls back and surfaces the error', () => {
  const storage = memoryStorage();
  const store = createTaskStore(storage, sequenceUuid());
  const kept = store.add('Keep me');

  storage.failWrites = true;
  assert.throws(() => store.add('Lost'), { name: 'QuotaExceededError' });
  storage.failWrites = false;

  assert.deepStrictEqual(store.list(), [{ id: kept.id, title: 'Keep me', completed: false }]);
});

test('quota failure on complete rolls back and surfaces the error', () => {
  const storage = memoryStorage();
  const store = createTaskStore(storage, sequenceUuid());
  const task = store.add('Pending');

  storage.failWrites = true;
  assert.throws(() => store.complete(task.id), { name: 'QuotaExceededError' });
  storage.failWrites = false;

  assert.strictEqual(store.list()[0].completed, false);
  assert.strictEqual(store.complete(task.id).completed, true);
});

test('operations make no network requests', () => {
  const calls = [];
  const originalFetch = globalThis.fetch;
  globalThis.fetch = (...args) => {
    calls.push(args);
    return Promise.reject(new Error('network disabled'));
  };

  try {
    const store = createTaskStore(memoryStorage(), sequenceUuid());
    const task = store.add('Offline');
    store.complete(task.id);
    store.list();
  } finally {
    globalThis.fetch = originalFetch;
  }

  assert.strictEqual(calls.length, 0);
});

test('source and page contain no network APIs or external references', () => {
  const pattern = /\b(fetch|XMLHttpRequest|WebSocket|sendBeacon|EventSource)\b|https?:\/\/|\bimport\s*\(/;
  for (const file of ['src/task_store.js', 'index.html']) {
    const source = fs.readFileSync(path.join(ROOT, file), 'utf8');
    assert.doesNotMatch(source, pattern, file);
  }
});
