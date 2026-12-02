"""Enrollment, drop and FIFO waitlist promotion for a single course offering.

Policy (see docs/DESIGN.md):
- A learner is eligible if they are known and have completed the prerequisite.
- Ineligible learners are rejected at enrollment and logged.
- At promotion time, an ineligible learner at the front of the waitlist is
  removed (skip and remove) and logged; the next eligible learner is promoted.
"""

from __future__ import annotations

import threading
from collections import deque
from dataclasses import dataclass
from enum import Enum


class Status(str, Enum):
    ENROLLED = "ENROLLED"
    WAITLISTED = "WAITLISTED"
    ALREADY_ENROLLED = "ALREADY_ENROLLED"
    ALREADY_WAITLISTED = "ALREADY_WAITLISTED"
    REJECTED_INELIGIBLE = "REJECTED_INELIGIBLE"
    DROPPED = "DROPPED"
    LEFT_WAITLIST = "LEFT_WAITLIST"
    NOT_ENROLLED = "NOT_ENROLLED"
    INVALID_REQUEST = "INVALID_REQUEST"


@dataclass(frozen=True)
class Result:
    ok: bool
    status: Status
    message: str
    promoted: str | None = None  # learner promoted from the waitlist, if any


@dataclass(frozen=True)
class Rejection:
    learner_id: str
    stage: str  # "enroll" or "promotion"
    reason: str


class CourseOffering:
    def __init__(
        self,
        offering_id: str,
        capacity: int,
        prerequisite: str,
        learners: dict[str, set[str]],
    ) -> None:
        if not isinstance(capacity, int) or isinstance(capacity, bool) or capacity < 1:
            raise ValueError("capacity must be a positive integer")
        self.offering_id = offering_id
        self.capacity = capacity
        self.prerequisite = prerequisite
        # Copy so callers can't change state behind the lock.
        self._learners: dict[str, set[str]] = {k: set(v) for k, v in learners.items()}
        self._enrolled: list[str] = []
        self._waitlist: deque[str] = deque()
        self._rejections: list[Rejection] = []
        self._lock = threading.Lock()

    # ---------- public operations ----------

    def enroll(self, learner_id: object) -> Result:
        with self._lock:
            invalid = self._validate(learner_id)
            if invalid:
                return invalid
            assert isinstance(learner_id, str)

            if learner_id in self._enrolled:
                return Result(True, Status.ALREADY_ENROLLED, f"{learner_id} is already enrolled")
            if learner_id in self._waitlist:
                pos = self._waitlist.index(learner_id) + 1
                return Result(True, Status.ALREADY_WAITLISTED, f"{learner_id} is already waitlisted at position {pos}")

            if not self._is_eligible(learner_id):
                reason = f"prerequisite {self.prerequisite} not completed"
                self._rejections.append(Rejection(learner_id, "enroll", reason))
                return Result(False, Status.REJECTED_INELIGIBLE, f"{learner_id} not eligible: {reason}")

            if len(self._enrolled) < self.capacity:
                self._enrolled.append(learner_id)
                return Result(True, Status.ENROLLED, f"{learner_id} enrolled")

            self._waitlist.append(learner_id)
            return Result(True, Status.WAITLISTED, f"course full; {learner_id} waitlisted at position {len(self._waitlist)}")

    def drop(self, learner_id: object) -> Result:
        with self._lock:
            invalid = self._validate(learner_id)
            if invalid:
                return invalid
            assert isinstance(learner_id, str)

            if learner_id in self._enrolled:
                self._enrolled.remove(learner_id)
                promoted = self._promote()
                msg = f"{learner_id} dropped"
                if promoted:
                    msg += f"; {promoted} promoted from waitlist"
                return Result(True, Status.DROPPED, msg, promoted)

            if learner_id in self._waitlist:
                self._waitlist.remove(learner_id)
                return Result(True, Status.LEFT_WAITLIST, f"{learner_id} removed from waitlist")

            return Result(False, Status.NOT_ENROLLED, f"{learner_id} is not enrolled or waitlisted; nothing changed")

    def update_completed_courses(self, learner_id: str, courses: set[str]) -> None:
        """Simulate eligibility changing over time (e.g. a prerequisite revoked)."""
        with self._lock:
            if learner_id not in self._learners:
                raise KeyError(learner_id)
            self._learners[learner_id] = set(courses)

    def snapshot(self) -> dict:
        with self._lock:
            return {
                "offering_id": self.offering_id,
                "capacity": self.capacity,
                "seats_available": self.capacity - len(self._enrolled),
                "enrolled": list(self._enrolled),
                "waitlist": list(self._waitlist),
                "rejections": list(self._rejections),
            }

    def check_invariants(self) -> None:
        with self._lock:
            enrolled, waitlist = self._enrolled, list(self._waitlist)
            assert len(enrolled) <= self.capacity, "over capacity"
            assert len(enrolled) == len(set(enrolled)), "duplicate enrollment"
            assert len(waitlist) == len(set(waitlist)), "duplicate waitlist entry"
            assert not set(enrolled) & set(waitlist), "learner both enrolled and waitlisted"
            if waitlist:
                assert len(enrolled) == self.capacity, "free seat while learners wait"

    # ---------- internal helpers (call only while holding the lock) ----------

    def _validate(self, learner_id: object) -> Result | None:
        if not isinstance(learner_id, str) or not learner_id.strip():
            return Result(False, Status.INVALID_REQUEST, "learner_id must be a non-empty string")
        if learner_id not in self._learners:
            return Result(False, Status.INVALID_REQUEST, f"unknown learner {learner_id}")
        return None

    def _is_eligible(self, learner_id: str) -> bool:
        return self.prerequisite in self._learners.get(learner_id, set())

    def _promote(self) -> str | None:
        """Fill one open seat from the front of the waitlist (skip and remove ineligible)."""
        while self._waitlist and len(self._enrolled) < self.capacity:
            candidate = self._waitlist.popleft()
            if self._is_eligible(candidate):
                self._enrolled.append(candidate)
                return candidate
            self._rejections.append(
                Rejection(candidate, "promotion", f"removed from waitlist: prerequisite {self.prerequisite} no longer met")
            )
        return None
