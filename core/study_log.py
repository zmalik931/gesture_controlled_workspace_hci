"""Usability-study data: task timing / error logging, SUS scoring and CSV export (pure Python)."""
from __future__ import annotations

import csv
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

DIR = Path(__file__).resolve().parent.parent / "study_logs"

SUS_QUESTIONS = [
    "I think that I would like to use this system frequently.",
    "I found the system unnecessarily complex.",
    "I thought the system was easy to use.",
    "I think that I would need the support of a technical person to be able to use this system.",
    "I found the various functions in this system were well integrated.",
    "I thought there was too much inconsistency in this system.",
    "I would imagine that most people would learn to use this system very quickly.",
    "I found the system very cumbersome to use.",
    "I felt very confident using the system.",
    "I needed to learn a lot of things before I could get going with this system.",
]


def sus_score(answers):
    """answers: ten ints 1..5 (1 = strongly disagree). Odd items: score-1, even items: 5-score; sum x 2.5."""
    if len(answers) != 10 or any(a not in (1, 2, 3, 4, 5) for a in answers):
        raise ValueError("SUS needs ten answers between 1 and 5")
    total = sum((a - 1) if i % 2 == 0 else (5 - a) for i, a in enumerate(answers))
    return total * 2.5


def sus_label(score):
    if score >= 80.3:
        return "Excellent (top 10 %)"
    if score >= 68:
        return "Good (above average)"
    if score >= 51:
        return "OK (below average)"
    return "Poor"


@dataclass
class TrialResult:
    participant: str
    condition: str          # "gesture" | "mouse"
    task: str
    completed: bool
    seconds: float
    errors: int
    assist: str = "off"     # target assistance: "off" | "on"


class StudyLog:
    def __init__(self, folder: Path = DIR):
        self.folder = Path(folder)
        self.trials: list[TrialResult] = []
        self._t0 = None
        self.errors = 0

    def start(self):
        self._t0, self.errors = time.monotonic(), 0

    def add_error(self):
        if self._t0 is not None:
            self.errors += 1

    def elapsed(self):
        return 0.0 if self._t0 is None else time.monotonic() - self._t0

    def finish(self, participant, condition, task, completed, assist="off"):
        result = TrialResult(participant, condition, task, completed, round(self.elapsed(), 2), self.errors, assist)
        self.trials.append(result)
        self._t0 = None
        return result

    # ---- CSV -------------------------------------------------------------------------------------
    def _append(self, name, header, row):
        self.folder.mkdir(parents=True, exist_ok=True)
        path = self.folder / name
        new = not path.exists()
        with path.open("a", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            if new:
                w.writerow(header)
            w.writerow(row)
        return path

    def save_trial(self, r: TrialResult):
        return self._append("tasks.csv", ["timestamp", "participant", "condition", "task", "completed", "seconds",
                                          "errors", "assist"],
                            [datetime.now().isoformat(timespec="seconds"), r.participant, r.condition, r.task,
                             int(r.completed), r.seconds, r.errors, r.assist])

    def save_sus(self, participant, condition, answers, fatigue, assist="off"):
        return self._append("sus.csv", ["timestamp", "participant", "condition", "sus_score", "arm_fatigue_1to5"]
                            + [f"q{i + 1}" for i in range(10)] + ["assist"],
                            [datetime.now().isoformat(timespec="seconds"), participant, condition,
                             sus_score(answers), fatigue] + list(answers) + [assist])