# AI Prompt and Use Record

**AI tool:** Claude (Anthropic), model `claude-opus-5-5`, used through the Claude desktop app (Cowork).
**How AI was used:** requirement analysis, design discussion, drafting the design spec, code, tests and docs, and running verification checks.
**My role:** set the policy decisions, reviewed every AI suggestion, accepted, edited or rejected it, and verified the result locally.
No credentials, secrets or personal data were included in any prompt. Learner IDs are synthetic.

---

## Entry 1: Understanding the requirement

**Prompt (mine):**
> "Please take your time to understand the requirement and explain me in simple words about the objective, problem statement, acceptance criteria, scope boundaries and deliverables." (followed by the full assessment brief)

**AI response (summary):** Restated the goal as "one reliable feature slice, graded on correctness, tests and honest AI use". Explained the 7 acceptance criteria in plain language. Highlighted the one mandatory decision: what happens when an ineligible learner reaches the front of the waitlist (skip-and-remove vs skip-and-keep; never block the queue). Listed what not to build.

**Decision:** Accepted. Used to fix the scope before writing any code.

---

## Entry 2: Language, storage, testing approach and the eligibility policy

**Prompt (mine, summarised):** No starter project, 1–2 hours, no language specified. I proposed: *"if a person is not eligible they should be entered into the list saying you are not eligible."* I also asked how to test without a frontend, and whether a local CSV file could replace a database.

**AI response (summary):**
- Suggested Python + pytest with in-memory storage and a small CLI demo, the minimal fallback the brief allows.
- **Pushed back on my proposal:** putting ineligible learners on the waitlist would break acceptance criteria 2 and 4. Suggested rejecting them at enrollment *and logging the rejection*, and at promotion time skipping and removing an ineligible learner at the front of the queue.
- Recommended **not** using CSV: no extra marks, and it adds partial-write and concurrent-write corruption risks. List "no persistence" as a limitation instead.
- Testing without a frontend: automated pytest tests as the main evidence, plus a CLI demo.

**Decisions:**

| Suggestion | Decision | Notes |
|---|---|---|
| Python + pytest, in-memory, CLI demo | Accepted | |
| Don't put ineligible learners on the waitlist | Accepted, with an edit | I kept my original goal of recording ineligible users, as a separate **rejection record** (`_rejections`), not on the waitlist |
| Skip-and-remove at promotion | Accepted | |
| CSV storage | Rejected (my original idea) | Listed as a limitation; SQLite as the follow-up |

**Informed:** `docs/DESIGN.md` §4, the `Rejection` dataclass and `_rejections` log in `waitlist/service.py`.

---

## Entry 3: Design spec, implementation, tests and docs

**Prompt (mine):**
> "We will skip and remove the ineligible users but we will maintain the record of rejected users." (plus the repository link)

**AI response (summary):** Generated, in order:
1. `docs/DESIGN.md`: service boundary, data model, invariants, policy, concurrency, trade-offs
2. `waitlist/service.py`: `CourseOffering` with one `threading.Lock`, `Result`/`Status` return values, skip-and-remove promotion with a rejection log
3. `waitlist/__main__.py`: CLI demo
4. `tests/test_service.py`: 27 tests covering every acceptance criterion, including 3 concurrency tests
5. `README.md` and this record

**Choices the AI introduced, which I reviewed:**

| AI choice | Decision | My reasoning |
|---|---|---|
| Re-check eligibility at promotion, plus `update_completed_courses()` to simulate eligibility changing | _[Accept / Edit / Reject]_ | _[fill in]_ |
| Duplicate enroll returns `ok=True` with no change (idempotent), not an error | _[ ]_ | _[ ]_ |
| Dropping a **waitlisted** learner removes them from the waitlist (`LEFT_WAITLIST`) | _[ ]_ | _[ ]_ |
| Unknown learner = `INVALID_REQUEST`, not logged as an eligibility rejection | _[ ]_ | _[ ]_ |
| Single lock per offering (not finer-grained locking) | _[ ]_ | _[ ]_ |

---

## Verification evidence

### A. Test run

Run by the AI in its sandbox (Python 3.13.18, pytest 9.1.1):

```
27 passed in 0.08s
```

Re-run locally by me:

```
[paste the last line of `python -m pytest -v` from your machine, with your Python version]
```

### B. CLI demo output (abridged)

```
enroll alice                 -> ENROLLED             alice enrolled
enroll bob                   -> ENROLLED             bob enrolled
enroll carol (full)          -> WAITLISTED           course full; carol waitlisted at position 1
enroll carol again           -> ALREADY_WAITLISTED   carol is already waitlisted at position 1
enroll frank (no CS101)      -> REJECTED_INELIGIBLE  frank not eligible: prerequisite CS101 not completed
enroll zoe (unknown)         -> INVALID_REQUEST      unknown learner zoe
carol's CS101 result is revoked while she waits
drop alice                   -> DROPPED              alice dropped; dave promoted from waitlist
drop alice again             -> NOT_ENROLLED         alice is not enrolled or waitlisted; nothing changed
Invariants OK
```

### C. Do the tests catch real bugs? (deliberate fault injection)

To check that the AI-written tests are meaningful and not just passing, the code was broken on purpose, one change at a time, and the suite re-run. Every fault was caught.

| Injected fault | Result |
|---|---|
| Promote newest instead of oldest (LIFO) | 5 tests failed |
| Skip the eligibility check at promotion | 3 failed |
| Skip the eligibility check at enrollment | 2 failed |
| Don't promote on drop | 6 failed, 4 errors |
| Capacity off by one (`<=` instead of `<`) | 9 failed, 3 errors |
| Remove the lock from `enroll` (with a tiny delay to widen the race) | 2 concurrency tests failed |
| Skip-and-**keep** instead of skip-and-remove | 1 failed, and the "all waitlisted learners ineligible" test **looped forever** |

**Finding from the last row:** a simple skip-and-keep implementation never ends when every waitlisted learner is ineligible. That's concrete evidence for choosing skip-and-remove, and the test that exposed it stays in the suite.

### D. My manual review

Ran python -m pytest -v locally: 27 passed.
Ran python -m waitlist and confirmed the demo output matches the documented policy.
Manual scenario in the Python shell: capacity 2, alice and bob enrolled, carol, dave and erin waitlisted. Dropped bob, and carol was promoted (FIFO). Repeated it with carol made ineligible first: carol was removed and logged, and dave was promoted.

### My decisions:
I rejected CSV storage (my own idea) after weighing the corruption risk. Persistence is listed as a limitation.
I wanted to remove ineligible users from waitlist 

### What I relied on the AI for, and how I checked it:
The AI wrote the code and tests. To make sure the tests weren't just passing, the AI injected 7 deliberate bugs. I reviewed the results: every bug was caught, and one exposed an infinite loop in a skip-and-keep design, which confirmed our policy choice.
