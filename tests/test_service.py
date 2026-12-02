import threading

import pytest

from waitlist import CourseOffering, Status

PREREQ = "CS101"


def make_course(capacity=2, extra=None):
    learners = {f"L{i}": {PREREQ} for i in range(1, 11)}  # L1..L10 eligible
    learners["NOPRE"] = set()  # never completed the prerequisite
    learners.update(extra or {})
    return CourseOffering("CS201", capacity, PREREQ, learners)


@pytest.fixture
def course():
    c = make_course()
    yield c
    c.check_invariants()  # every test must leave state consistent


# ---------- available capacity ----------

def test_enroll_succeeds_when_seat_free_and_prerequisite_met(course):
    r = course.enroll("L1")
    assert r.ok and r.status == Status.ENROLLED
    s = course.snapshot()
    assert s["enrolled"] == ["L1"]
    assert s["seats_available"] == 1


# ---------- full capacity ----------

def test_full_course_puts_eligible_learner_on_waitlist(course):
    course.enroll("L1")
    course.enroll("L2")
    r = course.enroll("L3")
    assert r.ok and r.status == Status.WAITLISTED
    s = course.snapshot()
    assert s["enrolled"] == ["L1", "L2"]
    assert s["waitlist"] == ["L3"]


# ---------- duplicates ----------

def test_duplicate_enroll_of_enrolled_learner_creates_no_record(course):
    course.enroll("L1")
    r = course.enroll("L1")
    assert r.ok and r.status == Status.ALREADY_ENROLLED
    assert course.snapshot()["enrolled"] == ["L1"]


def test_duplicate_enroll_of_waitlisted_learner_creates_no_record(course):
    course.enroll("L1")
    course.enroll("L2")
    course.enroll("L3")
    r = course.enroll("L3")
    assert r.ok and r.status == Status.ALREADY_WAITLISTED
    assert course.snapshot()["waitlist"] == ["L3"]


# ---------- FIFO promotion ----------

def test_drop_promotes_earliest_waitlisted_learner(course):
    for lid in ["L1", "L2", "L3", "L4", "L5"]:
        course.enroll(lid)
    r = course.drop("L1")
    assert r.ok and r.status == Status.DROPPED
    assert r.promoted == "L3"
    s = course.snapshot()
    assert s["enrolled"] == ["L2", "L3"]
    assert s["waitlist"] == ["L4", "L5"]


def test_multiple_drops_promote_in_fifo_order(course):
    for lid in ["L1", "L2", "L3", "L4", "L5"]:
        course.enroll(lid)
    assert course.drop("L1").promoted == "L3"
    assert course.drop("L2").promoted == "L4"
    assert course.drop("L3").promoted == "L5"
    assert course.snapshot()["waitlist"] == []


def test_drop_with_empty_waitlist_just_frees_a_seat(course):
    course.enroll("L1")
    r = course.drop("L1")
    assert r.status == Status.DROPPED and r.promoted is None
    assert course.snapshot()["seats_available"] == 2


# ---------- prerequisite failure and skip-and-remove policy ----------

def test_ineligible_learner_is_rejected_and_logged(course):
    r = course.enroll("NOPRE")
    assert not r.ok and r.status == Status.REJECTED_INELIGIBLE
    s = course.snapshot()
    assert "NOPRE" not in s["enrolled"] and "NOPRE" not in s["waitlist"]
    assert [(x.learner_id, x.stage) for x in s["rejections"]] == [("NOPRE", "enroll")]


def test_ineligible_learner_rejected_even_when_course_full(course):
    course.enroll("L1")
    course.enroll("L2")
    r = course.enroll("NOPRE")
    assert r.status == Status.REJECTED_INELIGIBLE
    assert course.snapshot()["waitlist"] == []


def test_ineligible_learner_at_front_is_skipped_removed_and_logged(course):
    for lid in ["L1", "L2", "L3", "L4"]:
        course.enroll(lid)
    course.update_completed_courses("L3", set())  # L3 loses eligibility while waiting
    r = course.drop("L1")
    assert r.promoted == "L4"
    s = course.snapshot()
    assert s["enrolled"] == ["L2", "L4"]
    assert "L3" not in s["waitlist"]
    assert ("L3", "promotion") in [(x.learner_id, x.stage) for x in s["rejections"]]


def test_all_waitlisted_ineligible_leaves_seat_open_and_waitlist_empty(course):
    for lid in ["L1", "L2", "L3", "L4"]:
        course.enroll(lid)
    course.update_completed_courses("L3", set())
    course.update_completed_courses("L4", set())
    r = course.drop("L1")
    assert r.promoted is None
    s = course.snapshot()
    assert s["enrolled"] == ["L2"]
    assert s["waitlist"] == []
    assert s["seats_available"] == 1


def test_removed_learner_who_regains_eligibility_rejoins_at_back(course):
    for lid in ["L1", "L2", "L3", "L4"]:
        course.enroll(lid)
    course.update_completed_courses("L3", set())
    course.drop("L1")  # L3 removed, L4 promoted
    course.enroll("L5")  # full -> waitlist
    course.update_completed_courses("L3", {PREREQ})
    assert course.enroll("L3").status == Status.WAITLISTED
    assert course.snapshot()["waitlist"] == ["L5", "L3"]


# ---------- invalid and repeated drops ----------

def test_repeated_drop_returns_clear_result_and_changes_nothing(course):
    course.enroll("L1")
    course.drop("L1")
    before = course.snapshot()
    r = course.drop("L1")
    assert not r.ok and r.status == Status.NOT_ENROLLED
    assert course.snapshot() == before


def test_drop_of_never_enrolled_learner_is_rejected(course):
    r = course.drop("L9")
    assert not r.ok and r.status == Status.NOT_ENROLLED


def test_drop_of_waitlisted_learner_removes_without_promotion(course):
    for lid in ["L1", "L2", "L3", "L4"]:
        course.enroll(lid)
    r = course.drop("L3")
    assert r.status == Status.LEFT_WAITLIST and r.promoted is None
    s = course.snapshot()
    assert s["enrolled"] == ["L1", "L2"]
    assert s["waitlist"] == ["L4"]


@pytest.mark.parametrize("bad_id", ["", "   ", None, 123, "UNKNOWN"])
def test_invalid_requests_return_clear_result_and_change_nothing(course, bad_id):
    course.enroll("L1")
    before = course.snapshot()
    for op in (course.enroll, course.drop):
        r = op(bad_id)
        assert not r.ok and r.status == Status.INVALID_REQUEST
    assert course.snapshot() == before


@pytest.mark.parametrize("bad_capacity", [0, -1, "2", True])
def test_invalid_capacity_is_refused(bad_capacity):
    with pytest.raises(ValueError):
        CourseOffering("X", bad_capacity, PREREQ, {})


# ---------- concurrency ----------

def run_concurrently(fn, args, threads=50):
    barrier = threading.Barrier(threads)
    results = []
    lock = threading.Lock()

    def worker(a):
        barrier.wait()  # release all threads at the same moment
        r = fn(a)
        with lock:
            results.append(r)

    ts = [threading.Thread(target=worker, args=(a,)) for a in args]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    return results


def test_concurrent_enrolls_never_exceed_capacity():
    learners = {f"C{i}": {PREREQ} for i in range(50)}
    course = CourseOffering("CS201", 5, PREREQ, learners)
    results = run_concurrently(course.enroll, list(learners))
    statuses = [r.status for r in results]
    assert statuses.count(Status.ENROLLED) == 5
    assert statuses.count(Status.WAITLISTED) == 45
    course.check_invariants()


def test_concurrent_duplicate_enrolls_create_one_record():
    course = make_course(capacity=1)
    results = run_concurrently(course.enroll, ["L1"] * 50)
    assert [r.status for r in results].count(Status.ENROLLED) == 1
    assert course.snapshot()["enrolled"] == ["L1"]
    course.check_invariants()


def test_concurrent_repeated_drops_promote_exactly_once():
    course = make_course(capacity=1)
    course.enroll("L1")
    course.enroll("L2")
    course.enroll("L3")
    results = run_concurrently(course.drop, ["L1"] * 50)
    assert [r.status for r in results].count(Status.DROPPED) == 1
    s = course.snapshot()
    assert s["enrolled"] == ["L2"]
    assert s["waitlist"] == ["L3"]
    course.check_invariants()
