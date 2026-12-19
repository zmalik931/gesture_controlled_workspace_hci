"""Summarise the user study.   Run:  python analyze_study.py
Reads study_logs/tasks.csv and study_logs/sus.csv. If someone repeated a task, only the last attempt counts."""
import csv
from pathlib import Path
from statistics import mean, stdev

LOGS = Path(__file__).resolve().parent / "study_logs"


def rows(name, keys):
    with (LOGS / name).open(newline="", encoding="utf-8") as fh:
        return list({tuple(r[k] for k in keys): r for r in csv.DictReader(fh)}.values())


def ms(values):
    if not values:
        return "-"
    return f"{mean(values):.1f} (SD {stdev(values) if len(values) > 1 else 0:.1f}, n={len(values)})"


def paired(title, table, first, second):
    """table: {participant: {(condition, assist): value}}. Wilcoxon test on people who did both sessions."""
    pairs = [(v[first], v[second]) for v in table.values() if first in v and second in v]
    if not pairs:
        return
    try:
        from scipy.stats import wilcoxon
        p = f"p = {wilcoxon(*zip(*pairs)).pvalue:.3f}" if len(pairs) >= 5 else "too few pairs"
    except ImportError:
        p = "install scipy for the p-value"
    except ValueError:
        p = "no difference to test"
    print(f"  {title} ({' '.join(first)} vs {' '.join(second)}): {len(pairs)} pairs, Wilcoxon {p}")


def compare(title, table):
    paired(title, table, ("gesture", "off"), ("mouse", "off"))
    paired(title, table, ("gesture", "off"), ("gesture", "on"))
    paired(title, table, ("mouse", "off"), ("mouse", "on"))


SESSIONS = [(c, a) for c in ("gesture", "mouse") for a in ("off", "on")]
tasks = rows("tasks.csv", ("participant", "condition", "assist", "task"))
sus = rows("sus.csv", ("participant", "condition", "assist"))
for task in ("Move", "Rotate", "Resize", "Combined"):
    print(f"\n{task}")
    times = {}
    for cond, assist in SESSIONS:
        r = [x for x in tasks if (x["task"], x["condition"], x["assist"]) == (task, cond, assist)]
        if not r:
            continue
        done = [x for x in r if x["completed"] == "1"]
        for x in done:
            times.setdefault(x["participant"], {})[(cond, assist)] = float(x["seconds"])
        print(f"  {cond:8} assist {assist:3} time s: {ms([float(x['seconds']) for x in done])} | "
              f"errors: {ms([int(x['errors']) for x in r])} | completed {len(done)}/{len(r)}")
    compare("time", times)

print("\nSUS (0-100) and arm fatigue (1-5)")
scores = {}
for cond, assist in SESSIONS:
    r = [x for x in sus if (x["condition"], x["assist"]) == (cond, assist)]
    if not r:
        continue
    for x in r:
        scores.setdefault(x["participant"], {})[(cond, assist)] = float(x["sus_score"])
    print(f"  {cond:8} assist {assist:3} SUS: {ms([float(x['sus_score']) for x in r])} | "
          f"fatigue: {ms([int(x['arm_fatigue_1to5']) for x in r])}")
compare("SUS", scores)