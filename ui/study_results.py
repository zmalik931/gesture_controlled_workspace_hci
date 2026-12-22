"""Study Results page (for the research team, behind an admin password).

Reads study_logs/tasks.csv and study_logs/sus.csv, shows averages, a chart and the raw tables,
and exports a summary CSV or a printable HTML report (open it in the browser, then Print > Save as PDF)."""
import hashlib
import time
import csv
import html
from datetime import datetime
from pathlib import Path
from statistics import mean, stdev

from PySide6.QtCore import QRectF, Qt, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QPainter, QPen
from PySide6.QtWidgets import (QComboBox, QFileDialog, QHBoxLayout, QHeaderView, QLineEdit, QMessageBox, QTableWidget,
                               QTableWidgetItem, QTabWidget, QVBoxLayout, QWidget)

from core.study_log import DIR
from ui.components import Card, GradientButton, ScrollPage, make_label
from ui.theme import MUTED, font

# Only a hash of the admin password is kept in the code. Default password: Gestura@2026
# To change it:  python -c "import hashlib; print(hashlib.sha256(b'NEW PASSWORD').hexdigest())"
ADMIN_HASH = "51aee454fd3a062825cf77d2d2a63342d3cd9dfedb11a3dcb62963ffc171d157"
LOCK_AFTER, LOCK_SECONDS = 5, 30            # after 5 wrong tries, wait 30 seconds
TASK_NAMES = ["Move", "Rotate", "Resize", "Combined"]
CONDITIONS = [("gesture", "off"), ("gesture", "on"), ("mouse", "off"), ("mouse", "on")]
COLORS = {("gesture", "off"): "#E0B3FF", ("gesture", "on"): "#9B4DFF",
          ("mouse", "off"): "#34D399", ("mouse", "on"): "#F59E0B"}
NA = "N/A"


def label_of(cond):
    return f"{'Gestures' if cond[0] == 'gesture' else 'Mouse'} - assistance {cond[1]}"


# ---- reading and calculating (no Qt needed) ----------------------------------------------------------------
def read_csv(path):
    path = Path(path)
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    for r in rows:
        r.setdefault("assist", "off")          # files written before the assistance option existed
        r["assist"] = r["assist"] or "off"
    return rows


def delete_participant(participant, folder=DIR):
    """Remove every row of one participant from tasks.csv and sus.csv (the header stays). Returns rows removed."""
    removed = 0
    for name in ("tasks.csv", "sus.csv"):
        path = Path(folder) / name
        if not path.exists():
            continue
        with path.open(newline="", encoding="utf-8") as fh:
            reader = csv.DictReader(fh)
            head, rows = reader.fieldnames, list(reader)
        keep = [r for r in rows if r["participant"] != participant]
        removed += len(rows) - len(keep)
        with path.open("w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=head)
            w.writeheader()
            w.writerows(keep)
    return removed


def last_attempts(rows, keys):
    """If a task was repeated, only the last attempt counts."""
    return list({tuple(r[k] for k in keys): r for r in rows}.values())


def mean_sd(values, digits=1):
    values = list(values)
    if not values:
        return NA
    sd = stdev(values) if len(values) > 1 else 0.0
    return f"{mean(values):.{digits}f} ± {sd:.{digits}f}"


def average(values, digits=1):
    values = list(values)
    return NA if not values else f"{mean(values):.{digits}f}"


def compute(tasks, sus):
    """Everything the page shows, as plain lists and dictionaries."""
    tasks = last_attempts(tasks, ("participant", "condition", "assist", "task"))
    sus = last_attempts(sus, ("participant", "condition", "assist"))
    done = [t for t in tasks if t["completed"] == "1"]
    out = {
        "participants": len({t["participant"] for t in tasks} | {s["participant"] for s in sus}),
        "sessions": len({(t["participant"], t["condition"], t["assist"]) for t in tasks}),
        "tasks": len(tasks), "completed": len(done),
        "avg_time": average(float(t["seconds"]) for t in done),
        "avg_errors": average(int(t["errors"]) for t in tasks),
        "avg_sus": average(float(s["sus_score"]) for s in sus),
        "avg_fatigue": average(int(s["arm_fatigue_1to5"]) for s in sus),
        "summary": [], "per_task": [], "chart": {},
    }
    for cond in CONDITIONS:
        t = [x for x in tasks if (x["condition"], x["assist"]) == cond]
        d = [x for x in t if x["completed"] == "1"]
        s = [x for x in sus if (x["condition"], x["assist"]) == cond]
        out["summary"].append([
            label_of(cond), str(len({x["participant"] for x in t})), mean_sd(float(x["seconds"]) for x in d),
            average((int(x["errors"]) for x in t), 2),
            NA if not t else f"{100 * len(d) / len(t):.0f} %",
            mean_sd(float(x["sus_score"]) for x in s), average(int(x["arm_fatigue_1to5"]) for x in s)])
    for name in TASK_NAMES:
        for cond in CONDITIONS:
            t = [x for x in tasks if x["task"] == name and (x["condition"], x["assist"]) == cond]
            if not t:
                continue
            d = [x for x in t if x["completed"] == "1"]
            out["per_task"].append([name, label_of(cond), str(len(t)), mean_sd(float(x["seconds"]) for x in d),
                                    average((int(x["errors"]) for x in t), 2), f"{100 * len(d) / len(t):.0f} %"])
            if d:
                out["chart"].setdefault(name, {})[cond] = mean(float(x["seconds"]) for x in d)
    return out


SUMMARY_HEAD = ["Condition", "Participants", "Time (s) mean ± SD", "Errors (mean)", "Completed", "SUS mean ± SD",
                "Arm fatigue (1-5)"]
TASK_HEAD = ["Task", "Condition", "Attempts", "Time (s) mean ± SD", "Errors (mean)", "Completed"]


# ---- exports -------------------------------------------------------------------------------------------------------------
def export_csv(path, data):
    with open(path, "w", newline="", encoding="utf-8-sig") as fh:          # utf-8-sig so Excel opens it correctly
        w = csv.writer(fh)
        w.writerow(["GESTURA study summary", datetime.now().strftime("%Y-%m-%d %H:%M")])
        w.writerow([])
        w.writerow(["Overview"])
        for k in ("participants", "sessions", "tasks", "completed", "avg_time", "avg_errors", "avg_sus", "avg_fatigue"):
            w.writerow([k, data[k]])
        w.writerow([])
        w.writerow(SUMMARY_HEAD)
        w.writerows(data["summary"])
        w.writerow([])
        w.writerow(TASK_HEAD)
        w.writerows(data["per_task"])


def _html_table(head, rows):
    th = "".join(f"<th>{html.escape(h)}</th>" for h in head)
    body = "".join("<tr>" + "".join(f"<td>{html.escape(str(c))}</td>" for c in r) + "</tr>" for r in rows)
    return f"<table><tr>{th}</tr>{body}</table>"


def export_html(path, data):
    cards = "".join(f"<div class='card'><b>{html.escape(str(data[k]))}</b><span>{label}</span></div>" for k, label in (
        ("participants", "Participants"), ("completed", "Tasks completed"), ("avg_time", "Avg task time (s)"),
        ("avg_errors", "Avg errors"), ("avg_sus", "Avg SUS (0-100)"), ("avg_fatigue", "Avg arm fatigue (1-5)")))
    page = f"""<!doctype html><html><head><meta charset="utf-8"><title>GESTURA study report</title><style>
body{{font-family:Segoe UI,Arial,sans-serif;max-width:980px;margin:32px auto;color:#1e293b;padding:0 16px}}
h1{{margin-bottom:0}} .sub{{color:#64748b;margin-top:4px}} .cards{{display:flex;flex-wrap:wrap;gap:12px;margin:20px 0}}
.card{{border:1px solid #cbd5e1;border-radius:10px;padding:12px 18px;min-width:140px}} .card b{{display:block;font-size:24px}}
.card span{{color:#64748b;font-size:13px}} table{{border-collapse:collapse;width:100%;margin:10px 0 26px}}
th,td{{border:1px solid #cbd5e1;padding:7px 10px;text-align:left;font-size:14px}} th{{background:#e2e8f0}}
.note{{color:#64748b;font-size:13px}}</style></head><body>
<h1>GESTURA usability study</h1><p class="sub">Generated {datetime.now():%d %b %Y, %H:%M}. Use Print &gt; Save as PDF to make a PDF.</p>
<div class="cards">{cards}</div>
<h2>Results by condition</h2>{_html_table(SUMMARY_HEAD, data["summary"])}
<h2>Results by task</h2>{_html_table(TASK_HEAD, data["per_task"])}
<p class="note">Method: every participant did four tasks (move, rotate, resize, combined) with hand gestures and with the
mouse, with target assistance off and on. If a task was repeated, only the last attempt is used. Times are for completed tasks
only. SUS = System Usability Scale (0-100). N/A means no data for that condition. Small samples are indicative, not proof.</p>
</body></html>"""
    Path(path).write_text(page, encoding="utf-8")


# ---- widgets -----------------------------------------------------------------------------------------------------------
class BarChart(QWidget):
    """Average completion time per task, one bar for each condition."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.data = {}
        self.setMinimumHeight(300)

    def set_data(self, data):
        self.data = data
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setFont(font(14, 500))
        x, y = 8, 6
        for cond in CONDITIONS:                                                # legend (wraps when the window is narrow)
            text = label_of(cond)
            tw = p.fontMetrics().horizontalAdvance(text)
            if x > 8 and x + 20 + tw > self.width():
                x, y = 8, y + 26
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(COLORS[cond]))
            p.drawRoundedRect(QRectF(x, y + 5, 14, 14), 4, 4)
            p.setPen(QColor(MUTED))
            p.drawText(QRectF(x + 20, y, tw + 4, 24), Qt.AlignVCenter | Qt.AlignLeft, text)
            x += 20 + tw + 20
        left, top, bottom = 48, y + 54, 36
        w, h = self.width() - left - 16, self.height() - top - bottom
        if not self.data:
            p.setPen(QColor(MUTED))
            p.drawText(QRectF(0, top, self.width(), h), Qt.AlignCenter, "No completed tasks yet")
            return
        top_value = max(v for d in self.data.values() for v in d.values()) * 1.15
        for i in range(5):                                                      # grid lines and seconds
            y = top + h - h * i / 4
            p.setPen(QPen(QColor(255, 255, 255, 30), 1))
            p.drawLine(left, int(y), left + w, int(y))
            p.setPen(QColor(MUTED))
            p.drawText(QRectF(0, y - 11, left - 8, 22), Qt.AlignRight | Qt.AlignVCenter, f"{top_value * i / 4:.0f}")
        group = w / len(TASK_NAMES)
        bar = min(34.0, group / 5.5)
        for gi, name in enumerate(TASK_NAMES):
            gx = left + gi * group + group / 2 - bar * 2
            for ci, cond in enumerate(CONDITIONS):
                v = self.data.get(name, {}).get(cond)
                if v is None:
                    continue
                bh = h * v / top_value
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(COLORS[cond]))
                p.drawRoundedRect(QRectF(gx + ci * bar, top + h - bh, bar - 4, bh), 4, 4)
                p.setPen(QColor("#EDE4F7"))
                p.drawText(QRectF(gx + ci * bar - 6, top + h - bh - 22, bar + 8, 20), Qt.AlignCenter, f"{v:.0f}")
            p.setPen(QColor(MUTED))
            p.drawText(QRectF(left + gi * group, top + h + 8, group, 24), Qt.AlignCenter, name)


def clear_layout(layout):
    """Remove every widget at once (hide first, so old widgets cannot show through the new ones)."""
    while layout.count():
        w = layout.takeAt(0).widget()
        if w is not None:
            w.hide()
            w.setParent(None)
            w.deleteLater()


def make_table(head, rows):
    t = QTableWidget(len(rows), len(head))
    t.setHorizontalHeaderLabels(head)
    t.verticalHeader().hide()
    t.verticalHeader().setDefaultSectionSize(40)
    t.horizontalHeader().setFixedHeight(64)
    t.horizontalHeader().setDefaultAlignment(Qt.AlignCenter | Qt.TextWordWrap)
    t.setEditTriggers(QTableWidget.NoEditTriggers)
    t.setSelectionMode(QTableWidget.NoSelection)
    t.setAlternatingRowColors(False)
    t.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
    t.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
    t.setStyleSheet("QTableWidget{background:#100919;border:1px solid #35214D;border-radius:12px;gridline-color:#35214D;"
                    "color:#F7F2FC;}QHeaderView::section{background:#1F1232;color:#EDE4F7;border:none;padding:8px;"
                    "font-weight:600;}")
    for r, row in enumerate(rows):
        for c, value in enumerate(row):
            item = QTableWidgetItem(str(value))
            item.setTextAlignment(Qt.AlignCenter if c else Qt.AlignLeft | Qt.AlignVCenter)
            t.setItem(r, c, item)
    t.setFixedHeight(min(720, 64 + 40 * max(1, len(rows)) + 6))
    return t


class StudyResultsPage(ScrollPage):
    def __init__(self, parent=None):
        super().__init__("Study Results", parent=parent)
        self.data = None
        self.unlocked = False

        self.lock_card = Card(radius=16, hover_glow=False)
        lay = QVBoxLayout(self.lock_card)
        lay.setContentsMargins(22, 20, 22, 22)
        lay.setSpacing(12)
        lay.addWidget(make_label("Admin access", 17, 700))
        lay.addWidget(make_label("For the research team.", 13, 400, MUTED, True))
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.Password)
        self.password.setPlaceholderText("Admin password")
        self.password.setMaximumWidth(360)
        self.password.returnPressed.connect(self._unlock)
        self.unlock_btn = GradientButton("Unlock", height=40)
        self.unlock_btn.setMaximumWidth(360)
        self.unlock_btn.clicked.connect(self._unlock)
        self.message = make_label("", 13, 600, "#F87171")
        for w in (self.password, self.unlock_btn, self.message):
            lay.addWidget(w)
        self.body.addWidget(self.lock_card)

        self.content = QWidget()
        cl = QVBoxLayout(self.content)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(22)
        self.cards_row = QHBoxLayout()
        self.cards_row.setSpacing(14)
        cl.addLayout(self.cards_row)
        self.empty = make_label("", 13, 600, "#FBBF24", True)
        cl.addWidget(self.empty)
        self.chart = BarChart()
        chart_card = Card(radius=16, hover_glow=False)
        chl = QVBoxLayout(chart_card)
        chl.setContentsMargins(18, 16, 18, 16)
        chl.addWidget(make_label("Average time to complete each task (seconds)", 15, 700))
        chl.addWidget(self.chart)
        cl.addWidget(chart_card)
        self.tables = QVBoxLayout()
        self.tables.setSpacing(18)
        cl.addLayout(self.tables)
        self.raw = QTabWidget()
        self.raw.setStyleSheet("QTabBar::tab{background:#1F1232;color:#EDE4F7;padding:10px 20px;border-radius:12px;margin:2px 6px 8px 0;font-weight:600;}QTabBar::tab:hover{background:#3A2157;}"
                               "QTabBar::tab:selected{background:#A843D9;color:white;}QTabWidget::pane{border:none;}")
        cl.addWidget(make_label("Raw data (the CSV files)", 15, 700))
        cl.addWidget(self.raw)
        buttons = QHBoxLayout()
        buttons.setSpacing(10)
        for text, slot, primary in (("Export CSV", self._export_csv, True),
                                    ("Export report (HTML / PDF)", self._export_html, True),
                                    ("Open CSV folder", self._open_folder, False),
                                    ("Lock", self._lock, False)):
            b = GradientButton(text, primary=primary, height=40)
            b.clicked.connect(slot)
            buttons.addWidget(b)
        cl.addLayout(buttons)
        manage = GradientButton("Manage data", primary=False, height=42)       # the delete row opens from here
        cl.addWidget(manage, 0, Qt.AlignLeft)
        self.delete_box = QWidget()
        delete_row = QHBoxLayout(self.delete_box)
        delete_row.setContentsMargins(0, 0, 0, 0)
        delete_row.setSpacing(8)
        delete_row.addWidget(make_label("Remove one participant:", 14, 500))
        self.who = QComboBox()
        self.who.setMinimumWidth(110)
        delete_row.addWidget(self.who)
        delete_btn = GradientButton("Remove", primary=False, height=42, danger=True)
        delete_btn.clicked.connect(self._delete_participant)
        delete_row.addWidget(delete_btn)
        delete_row.addStretch(1)
        self.delete_box.hide()
        manage.clicked.connect(lambda: self.delete_box.setVisible(not self.delete_box.isVisible()))
        cl.addWidget(self.delete_box)
        self.status = make_label("", 12, 600, "#34D399", True)
        cl.addWidget(self.status)
        self.body.addWidget(self.content)
        self.body.addStretch(1)
        self._lock()

    # ---- lock / unlock ------------------------------------------------------------------------------------------
    def _lock(self):
        self.unlocked = False
        self.content.hide()
        self.lock_card.show()
        self.password.clear()
        self.message.setText("")
        self.delete_box.hide()

    def _unlock(self):
        now = time.monotonic()
        if now < getattr(self, "_locked_until", 0.0):
            self.message.setText(f"Too many wrong tries. Wait {self._locked_until - now:.0f} s.")
            return
        if hashlib.sha256(self.password.text().encode("utf-8")).hexdigest() == ADMIN_HASH:
            self._fails = 0
            self.password.clear()
            self.unlocked = True
            self.lock_card.hide()
            self.content.show()
            self.refresh()
        else:
            self._fails = getattr(self, "_fails", 0) + 1
            if self._fails >= LOCK_AFTER:
                self._fails, self._locked_until = 0, now + LOCK_SECONDS
                self.message.setText(f"Too many wrong tries. Wait {LOCK_SECONDS} s.")
            else:
                self.message.setText("Wrong password.")
            self.password.selectAll()

    def hideEvent(self, e):
        self._lock()                                  # leaving the page locks it again
        super().hideEvent(e)

    def showEvent(self, e):
        super().showEvent(e)
        if not self.unlocked:
            self.password.setFocus()

    # ---- showing the data --------------------------------------------------------------------------------------------
    def refresh(self):
        if not self.unlocked:
            return
        tasks, sus = read_csv(DIR / "tasks.csv"), read_csv(DIR / "sus.csv")
        self.data = d = compute(tasks, sus)
        self.status.setText("")
        self.empty.setText("" if tasks else "No study data yet. Run a session on the Usability Study page first.")
        clear_layout(self.cards_row)
        for value, label in ((d["participants"], "Participants"), (f"{d['completed']} / {d['tasks']}", "Tasks completed"),
                             (d["avg_time"], "Avg task time (s)"), (d["avg_errors"], "Avg errors per task"),
                             (d["avg_sus"], "Avg SUS (0-100)"), (d["avg_fatigue"], "Avg arm fatigue (1-5)")):
            card = Card(radius=14, hover_glow=False)
            cl = QVBoxLayout(card)
            cl.setContentsMargins(16, 12, 16, 12)
            cl.setSpacing(2)
            cl.addWidget(make_label(str(value), 24, 700))
            cl.addWidget(make_label(label, 12, 400, MUTED, True))
            self.cards_row.addWidget(card, 1)
        self.chart.set_data(d["chart"])
        self.who.clear()
        self.who.addItems(sorted({r["participant"] for r in tasks} | {r["participant"] for r in sus}))
        clear_layout(self.tables)
        self.tables.addWidget(make_label("Results by condition", 15, 700))
        self.tables.addWidget(make_table(SUMMARY_HEAD, d["summary"]))
        self.tables.addWidget(make_label("Results by task", 15, 700))
        self.tables.addWidget(make_table(TASK_HEAD, d["per_task"]))
        self.raw.clear()
        for name, rows in (("tasks.csv", tasks), ("sus.csv", sus)):
            head = list(rows[0].keys()) if rows else ["(no data yet)"]
            self.raw.addTab(make_table(head, [[r.get(h, "") for h in head] for r in rows]), name)

    # ---- buttons ---------------------------------------------------------------------------------------------------------
    def _save(self, title, name, kind):
        path, _ = QFileDialog.getSaveFileName(self, title, str(Path.home() / name), kind)
        return path

    def _export_csv(self):
        if self.data is None:
            return
        path = self._save("Export summary", "gestura_study_summary.csv", "CSV files (*.csv)")
        if path:
            export_csv(path, self.data)
            self.status.setText(f"Saved {path}")

    def _export_html(self):
        if self.data is None:
            return
        path = self._save("Export report", "gestura_study_report.html", "HTML files (*.html)")
        if path:
            export_html(path, self.data)
            self.status.setText(f"Saved {path}. Open it in a browser and choose Print > Save as PDF.")
            QDesktopServices.openUrl(QUrl.fromLocalFile(path))

    def _delete_participant(self):
        who = self.who.currentText()
        if not who:
            self.status.setText("No participant to delete.")
            return
        ask = QMessageBox.question(self, "Delete results",
                                   f"Delete ALL results of participant {who}?\n\nThe rows are removed from tasks.csv "
                                   "and sus.csv as well. This cannot be undone.",
                                   QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if ask != QMessageBox.Yes:
            return
        try:
            removed = delete_participant(who)
        except OSError as exc:
            self.status.setText(f"Could not delete: {exc}")
            return
        self.refresh()
        self.status.setText(f"Deleted {who}: {removed} row(s) removed from the CSV files.")

    def _open_folder(self):
        DIR.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(DIR)))
