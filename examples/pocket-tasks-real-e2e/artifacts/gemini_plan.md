To implement the "Pocket Tasks" tracker while adhering to the specified acceptance criteria, I propose using a single HTML file with embedded JavaScript and `localStorage`.

**Implementation Plan:**
1. **Data Structure:** Tasks will be stored as an array of objects in `localStorage` under the key `pocket-tasks`. Each object contains `id` (a generated `crypto.randomUUID()` string) and `completed` (a boolean).
2. **Persistence:** The `localStorage` API ensures all data remains on the device, satisfying the "no network requests" requirement.
3. **Idempotency:** The completion function will update a task's `completed` status to `true` only if it is currently `false`. Subsequent calls to mark an already completed task as `true` will result in no state change, ensuring idempotency.
4. **UI:** A simple list view with a checkbox for each task. The ID will be bound to the DOM element to facilitate specific state toggling.

**Invariants:** All criteria (persistent IDs, idempotent completion, no network calls) are preserved. No unavoidable loss identified.