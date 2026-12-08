'use strict';

const STORAGE_KEY = 'pocket-tasks';

function createTaskStore(storage, uuid) {
  let tasks = load();

  function load() {
    const raw = storage.getItem(STORAGE_KEY);
    if (raw === null) return [];
    const parsed = JSON.parse(raw);
    if (!Array.isArray(parsed)) throw new Error('Corrupt task data');
    return parsed;
  }

  // Persist before swapping in-memory state so a failed write leaves the prior state intact.
  function commit(next) {
    storage.setItem(STORAGE_KEY, JSON.stringify(next));
    tasks = next;
  }

  return {
    list() {
      return tasks.map((task) => ({ ...task }));
    },

    add(title) {
      const clean = typeof title === 'string' ? title.trim() : '';
      if (!clean) throw new Error('Task title is required');

      const id = uuid();
      if (tasks.some((task) => task.id === id)) {
        throw new Error('Duplicate task ID');
      }

      const task = { id, title: clean, completed: false };
      commit([...tasks, task]);
      return { ...task };
    },

    complete(id) {
      const index = tasks.findIndex((task) => task.id === id);
      if (index === -1) throw new Error('Task not found');
      if (tasks[index].completed) return { ...tasks[index] };

      const next = tasks.map((task, i) => (i === index ? { ...task, completed: true } : task));
      commit(next);
      return { ...next[index] };
    },
  };
}

if (typeof module !== 'undefined' && module.exports) {
  module.exports = { createTaskStore, STORAGE_KEY };
} else {
  globalThis.PocketTasks = { createTaskStore, STORAGE_KEY };
}
