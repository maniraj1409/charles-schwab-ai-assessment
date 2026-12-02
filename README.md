# Course Waitlist: AI-Assisted Engineering Assessment

Enrollment, drop and FIFO waitlist promotion for **one course offering**.
No starter project was supplied, so this uses the minimal fallback from the brief: a Python module with an in-memory store, a CLI demo and pytest tests. No frontend, database or deployment.

| Document | Contents |
|---|---|
| [docs/DESIGN.md](docs/DESIGN.md) | Service boundary, data model, invariants, waitlist policy, concurrency, trade-offs |
| [docs/AI_USAGE.md](docs/AI_USAGE.md) | Prompts, AI responses, accept/edit/reject decisions, verification evidence |

## Key assumptions

- **Prerequisite:** a learner is eligible if they have completed the offering's prerequisite course (e.g. `CS101`). Eligibility is checked at enrollment **and again at promotion**.
- **Ineligible learners: skip and remove, with a record.** They are rejected at enrollment. If one reaches the front of the waitlist after losing eligibility, they are removed and the next eligible learner is promoted. Both cases are logged in a rejection record.
- **Duplicates are safe:** repeating an enroll returns `ALREADY_ENROLLED` / `ALREADY_WAITLISTED` and changes nothing.
- **Bad requests** (empty, unknown learner, repeated drop) return a clear status and change nothing.

## Setup and run

Requires Python 3.10+.

```bash
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt

python -m pytest -v                # run all tests
python -m waitlist                 # run the CLI demo scenario
```

## Project layout

```
waitlist/service.py     CourseOffering: enroll, drop, promotion, invariants
waitlist/__main__.py    CLI demo
tests/test_service.py   Focused tests (27 cases)
docs/DESIGN.md          Design specification
docs/AI_USAGE.md        AI prompt and use record
```

## Acceptance criteria → tests

| # | Criterion | Tests |
|---|---|---|
| 1 | Enroll with capacity and prerequisite met | `test_enroll_succeeds_when_seat_free_and_prerequisite_met` |
| 2 | Full → waitlist once; no duplicate records | `test_full_course_puts_eligible_learner_on_waitlist`, `test_duplicate_enroll_*`, `test_concurrent_duplicate_enrolls_create_one_record` |
| 3 | Drop → earliest eligible promoted | `test_drop_promotes_earliest_waitlisted_learner`, `test_multiple_drops_promote_in_fifo_order` |
| 4 | Ineligible never enrolled or promoted; policy consistent | `test_ineligible_learner_*`, `test_all_waitlisted_ineligible_*`, `test_removed_learner_who_regains_eligibility_rejoins_at_back` |
| 5 | Invalid requests and duplicate drops don't corrupt state | `test_repeated_drop_*`, `test_drop_of_*`, `test_invalid_requests_*`, `test_invalid_capacity_is_refused` |
| 6 | Concurrency | `test_concurrent_enrolls_never_exceed_capacity`, `test_concurrent_duplicate_enrolls_create_one_record`, `test_concurrent_repeated_drops_promote_exactly_once` |
| 7 | AI use recorded and verified | [docs/AI_USAGE.md](docs/AI_USAGE.md) |

Every test also runs `check_invariants()` at teardown: never over capacity, no duplicates, nobody both enrolled and waitlisted, no free seat while someone waits.

## Limitations and follow-up risks

1. **No persistence.** State is lost on restart. Follow-up: SQLite/PostgreSQL with transactions.
2. **Single process only.** The lock protects one process. Running several instances would need database-level guarantees (row lock with `SELECT ... FOR UPDATE`, or a conditional update on the seat count plus a unique constraint on enrollment).
3. **Eligibility source is a local dictionary.** A real system would call a student records service. Promotion then depends on that service being available and up to date, and needs a decision on what to do if it's down (fail closed: don't promote).
4. **Promotion is automatic and silent.** There's no notification, and no "accept within 24 hours" step, so a promoted learner may no longer want the seat.
5. **Rejection log** has no timestamps and grows without limit. It's an in-memory audit stand-in, not a compliance-grade audit log.
6. **Not supported:** changing capacity after creation, waitlist size limits, priority groups. All out of scope by design.
7. **Concurrency tests** use threads in one process. They show the lock works, but they don't prove behaviour under multi-instance deployment.
