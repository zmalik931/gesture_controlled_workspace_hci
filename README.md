# GESTURA
**Gesture-Controlled Virtual Interior Design Studio** (HCI semester project)

Design a room in 3D using your hands. A webcam tracks your hand with MediaPipe, and simple gestures
select, move, rotate and resize furniture in an OpenGL room. Mouse and keyboard work everywhere too.

## Features
- 3D room workspace: add, move, rotate and resize furniture, with undo and collision checking
- Furniture library and ready-made room templates
- Save and reopen projects
- Gesture tutorial with practice pads, plus a quick first-run calibration
- Settings that apply live: pinch sensitivity, smoothing, dominant hand, snapping, accessibility options
- Built-in usability study: timed tasks (gestures vs mouse) and a SUS questionnaire, saved as CSV
- Help dialog (F1) and keyboard shortcuts
- **Adaptive assistant** that learns from how you use gestures (see below)

## Intelligent assistance
While hand tracking is on, GESTURA learns from how you use it (`tracking/adaptive.py`):

| Part | Kind | What it does |
|---|---|---|
| Pinch adapter | Adaptive | Tunes pinch sensitivity to your hand. Near misses (fingers almost close enough, then open) make it easier; brief pinches on empty space, or undoing a move straight away, make it stricter. Small, rate-limited steps, bounded by what was measured about your hand. |
| Fatigue monitor | Affective | Estimates arm fatigue from your wrist slowly dropping, fingertip tremor rising compared with the start of the session, time with your arm raised and missed grabs. When you seem tired it steadies the cursor, suggests a break, then offers dwell-click. After you rest, the cursor speed comes back. |
| Frustration monitor | Affective | Repeated blocked moves, missed grabs and undos in a short time trigger help for the gesture that is causing trouble, and switch on **calm mode** for one minute: grabbing reaches further and a slipping pinch is forgiven for longer. The status chip counts down; Undo or the *Ease up when I seem stuck* setting turns it off. Emotion is inferred from behaviour only, never from the face. |
| Target assistance | Predictive | Predicts the piece you are reaching for from the direction and speed of your hand, forgives a brief slip, pulls pieces flush to walls and clicks rotation into place at 45° steps. |
| Mastery tracker | Adaptive | Counts successes and misses per gesture across sessions. Hints fade once a gesture is mastered and come back if it starts failing. |

Design rules (mixed initiative: the assistant suggests, you decide):
- It never changes your design, only interaction settings and tips.
- Every change is shown with its reason and an **Undo** button (pinch it, click it or dwell on it).
- If you undo a change, or set that value yourself, it stops adjusting that setting for the session.
- Each part can be switched off in **Settings → Assistance**.
- What it learns is stored only on this computer in `profile.json` (numbers and counts, never images).
  **Settings → See what GESTURA has learned** shows all of it and can erase it.

## Other HCI safeguards
- **Room types look different** (wall, floor, rug and window colours), so the choice on *Choose a Room* has a visible result.
- **Autosave**: a project you have saved once is saved again every minute while it changes (Settings → Workspace).
  New designs are never autosaved, so no project appears that you did not ask for.
- **Usability study**: the participant number sets the order (odd: gestures first, even: mouse first) for
  counterbalancing, and *Practice first (not recorded)* gives a warm-up that is not saved.
- **Study Results password**: default `Gestura@2026`. Only its hash is in the code (`ui/study_results.py`, where the
  comment says how to change it); after 5 wrong tries it waits 30 seconds.

## Gestures
| Gesture | Action |
|---|---|
| Pinch (thumb + index finger) over an item | Select |
| Pinch and move your hand | Move the item |
| Pinch the round handle above the selected item and move left / right | Rotate the item |
| Pinch a 15° button beside the handle (keep pinching to repeat) | Rotate in steps |
| Index + middle finger up, then turn your hand | Rotate the item (shortcut) |
| Pinch with both hands, then move them apart / together | Resize the item |
| Hold a closed fist for about 1 second | Pause / resume gestures |

## Requirements
- Windows (the camera code uses DirectShow)
- A webcam
- **Python 3.12** (MediaPipe does not support 3.13 / 3.14 yet)

## Setup
```
py -3.12 -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```
If activation fails with "running scripts is disabled", run this once:
`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`

## Run
From the main project folder, with the virtual environment active:
```
python main.py
```
Other scripts:
- `python hand_test.py`: camera and hand-tracking check only
- `python tests/test_gesture_engine.py`: automated tests for the gesture engine
- `python tests/test_adaptive.py`: automated tests for the adaptive assistant and the user profile

## Look and feel
- All colours, text sizes and the font live in `ui/theme.py`; change a value there and the whole app follows.
- The font is Montserrat (open source, SIL OFL), bundled in `assets/fonts/`, so it looks the same on every computer.
- Buttons grow when you point at them, with the mouse or your hand. **Settings → Accessibility → Reduce motion** turns
  this off.

## Project structure
```
main.py          app entry point (window, navigation, shortcuts)
camera.py        webcam reader (ffmpeg, background thread)
core/            app logic without UI: scene, furniture catalog, collision, undo history,
                 settings, calibration, project storage, templates, study logging, user profile
tracking/        hand tracking: camera + MediaPipe worker thread, gesture engine, adaptive assistant
ui/              PySide6 pages: welcome, dashboard, 3D view, library, tutorial, study, settings, help
models/          MediaPipe hand landmark model
tests/           gesture engine tests
```

## Files created when the app runs
These are personal to each computer and are not committed to Git:
- `settings.json`: your settings and calibration
- `projects/`: saved designs
- `study_logs/`: usability study results (`tasks.csv`, `sus.csv`)
- `profile.json`: what the adaptive assistant has learned about you (erase it from Settings)

## Troubleshooting
- **No camera picture:** close other apps using the webcam (Zoom, Teams, the Camera app).
- **Hand not detected / "too dark":** add light in front of you and keep your hand inside the camera view.
- **Pinch too hard or too easy to trigger:** change Pinch sensitivity on the Settings page, or re-run calibration.
- **`pip install` fails building packages:** check `python --version` shows 3.12.
