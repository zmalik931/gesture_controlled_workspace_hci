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

## Gestures
| Gesture | Action |
|---|---|
| Pinch (thumb + index finger) over an item | Select |
| Pinch and move your hand | Move the item |
| Index + middle finger up, then turn your hand | Rotate the item |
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

## Project structure
```
main.py          app entry point (window, navigation, shortcuts)
camera.py        webcam reader (ffmpeg, background thread)
core/            app logic without UI: scene, furniture catalog, collision, undo history,
                 settings, calibration, project storage, templates, study logging
tracking/        hand tracking: camera + MediaPipe worker thread, gesture engine
ui/              PySide6 pages: welcome, dashboard, 3D view, library, tutorial, study, settings, help
models/          MediaPipe hand landmark model
tests/           gesture engine tests
```

## Files created when the app runs
These are personal to each computer and are not committed to Git:
- `settings.json`: your settings and calibration
- `projects/`: saved designs
- `study_logs/`: usability study results (`tasks.csv`, `sus.csv`)

## Troubleshooting
- **No camera picture:** close other apps using the webcam (Zoom, Teams, the Camera app).
- **Hand not detected / "too dark":** add light in front of you and keep your hand inside the camera view.
- **Pinch too hard or too easy to trigger:** change Pinch sensitivity on the Settings page, or re-run calibration.
- **`pip install` fails building packages:** check `python --version` shows 3.12.
