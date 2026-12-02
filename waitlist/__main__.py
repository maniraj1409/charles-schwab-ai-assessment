"""CLI demo: python -m waitlist

Walks through one scenario so a reviewer can see the behaviour without reading tests.
"""

from waitlist import CourseOffering


def show(label: str, result) -> None:
    print(f"{label:<28} -> {result.status.value:<20} {result.message}")


def main() -> None:
    learners = {
        "alice": {"CS101"},
        "bob": {"CS101"},
        "carol": {"CS101"},
        "dave": {"CS101"},
        "erin": {"CS101"},
        "frank": set(),  # has not completed CS101
    }
    course = CourseOffering("CS201-FALL", capacity=2, prerequisite="CS101", learners=learners)
    print("Course CS201-FALL: capacity 2, prerequisite CS101\n")

    show("enroll alice", course.enroll("alice"))
    show("enroll bob", course.enroll("bob"))
    show("enroll carol (full)", course.enroll("carol"))
    show("enroll dave (full)", course.enroll("dave"))
    show("enroll erin (full)", course.enroll("erin"))
    show("enroll carol again", course.enroll("carol"))
    show("enroll frank (no CS101)", course.enroll("frank"))
    show("enroll zoe (unknown)", course.enroll("zoe"))

    print("\ncarol's CS101 result is revoked while she waits")
    course.update_completed_courses("carol", set())
    show("drop alice", course.drop("alice"))
    show("drop alice again", course.drop("alice"))

    state = course.snapshot()
    print("\nFinal state")
    print("  enrolled:  ", state["enrolled"])
    print("  waitlist:  ", state["waitlist"])
    print("  seats free:", state["seats_available"])
    print("  rejections:")
    for r in state["rejections"]:
        print(f"    - {r.learner_id} at {r.stage}: {r.reason}")

    course.check_invariants()
    print("\nInvariants OK")


if __name__ == "__main__":
    main()
