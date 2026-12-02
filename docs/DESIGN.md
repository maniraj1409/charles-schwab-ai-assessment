# Design Specification: Course Waitlist

## 1. Scope

One course offering with a fixed capacity. Three operations: **enroll**, **drop**, and automatic **FIFO waitlist promotion** when a seat opens.

Out of scope: frontend, course catalog, multiple offerings or terms, payments, identity, deployment, persistent database, configurable policy engine.

No starter project was supplied, so this is the minimal fallback the brief allows: a Python module with an in-memory store, a small CLI demo, and pytest tests.

## 2. Service boundary

A single class, `CourseOffering` (`waitlist/service.py`). Callers (tests, the CLI demo, or a future API layer) use only its public methods:

| Method | Purpose |
|---|---|
| `enroll(learner_id) -> Result` | Enroll if a seat is free; otherwise add to the waitlist |
| `drop(learner_id) -> Result` | Drop an enrolled learner (then promote), or withdraw a waitlisted learner |
| `update_completed_courses(learner_id, courses)` | Change a learner's completed courses (simulates eligibility changing over time) |
| `snapshot() -> dict` | Read-only copy of the current state |
| `check_invariants()` | Raises `AssertionError` if any invariant is broken (used by tests) |

Every operation returns a `Result(ok, status, message, promoted)`. Bad input never raises an exception to the caller and never changes state.

## 3. Data model (in memory)

| Field | Type | Meaning |
|---|---|---|
| `capacity` | int ≥ 1 | Number of seats |
| `prerequisite` | str | Course ID the learner must have completed, e.g. `CS101` |
| `_learners` | dict: learner_id → set of completed course IDs | Known learners (stand-in for a student records system) |
| `_enrolled` | list of learner_id | Enrolled learners, in enrollment order |
| `_waitlist` | deque of learner_id | Waitlist, front = earliest |
| `_rejections` | list of `Rejection(learner_id, stage, reason)` | Audit log of ineligible learners: rejected at enrollment or removed at promotion |

## 4. Rules and assumptions

**Prerequisite rule.** A learner is eligible when they are a known learner and their completed courses include the offering's prerequisite. Eligibility is checked **at enrollment** and **again at promotion**, because it can change while the learner waits (for example, a prerequisite result is revoked).

**Waitlist policy: skip and remove (with a record).**

- An ineligible learner who tries to enroll is **rejected**. They are not enrolled or waitlisted, and the rejection is logged (`stage="enroll"`).
- When a seat opens, the waitlist is scanned from the front. An ineligible learner at the front is **removed** from the waitlist and logged (`stage="promotion"`). The next learner is then checked. The first eligible learner is enrolled.
- Why: the queue never gets stuck, nobody is skipped repeatedly, and the learner gets a clear outcome. Trade-off: a learner who later becomes eligible again must rejoin at the back.

**Duplicates are idempotent.** Enrolling a learner who is already enrolled or already waitlisted returns `ALREADY_ENROLLED` / `ALREADY_WAITLISTED` with `ok=True` and changes nothing.

**Drop rules.**

- Dropping an enrolled learner frees a seat and triggers promotion.
- Dropping a waitlisted learner removes them from the waitlist (no seat opens, no promotion).
- Dropping a learner who is neither enrolled nor waitlisted (including a repeated drop) returns `NOT_ENROLLED` with `ok=False` and changes nothing.

**Invalid requests.** An empty, non-string or unknown learner ID returns `INVALID_REQUEST` with `ok=False` and changes nothing. Unknown learners are not logged as rejections, since they are invalid input rather than an eligibility decision.

## 5. Invariants (always true after every operation)

1. `len(enrolled) <= capacity`
2. No learner appears twice in `enrolled` or twice in `waitlist`.
3. No learner is both enrolled and waitlisted.
4. Every enrolled learner was eligible at the moment they were enrolled.
5. If the waitlist is non-empty, the course is full: no seat stays empty while someone waits.

`check_invariants()` asserts 1, 2, 3 and 5. Invariant 4 is enforced by the code path (eligibility is checked before every enrollment) and covered by tests.

## 6. Concurrency approach

All public methods run inside one `threading.Lock`. Each operation (check, then change state, then promote) is therefore atomic: two concurrent requests can never both take the last seat, and a learner can't be added twice. Python's GIL does not make these multi-step operations atomic on its own, so the lock is required.

A single lock is enough for one offering. With a real database, the same guarantee would come from a transaction with row locking (`SELECT ... FOR UPDATE`) or a unique constraint plus a conditional update on the seat count.

## 7. Key trade-offs

| Decision | Chosen | Alternative | Why |
|---|---|---|---|
| Storage | In memory | CSV file / SQLite | The brief allows it. A CSV adds corruption and partial-write risks without adding value |
| Ineligible at front of queue | Skip and remove, logged | Skip and keep | Queue never blocks; simple to reason about and test |
| Duplicate enroll | Idempotent `ok=True` no-op | Error | Safe for client retries; no duplicate records |
| Concurrency | One lock per offering | Fine-grained locks | Simplest correct option for one offering |
