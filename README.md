# "I Love You" Interactive ASCII Eyes

Turns your close-up photo (`WhatsApp Image 2026-12-24 at 23.23.20.jpeg`, 1600×738) into **proper crisp monospace ASCII art** formed by repeating **`I LOVE YOU`** letters on pure black — with live animation and full interactivity.

## Open the Interactive Animated App

Double-click [`iloveyou_eye.html`](iloveyou_eye.html) in Chrome or Edge — your photo is **already embedded offline**, so it starts animating immediately:

- **Animation Modes**: `Reveal` (scramble typewriter unveil), `Shimmer` (gentle sparkle wave on her eyes), `Heartbeat` (romantic double-pulse), `Scroll Text` (living flowing `I LOVE YOU` letters), `Still`.
- **Interactive Controls**:
  - **Hover / drag** over her eyes for a soft glowing focus spotlight.
  - **Click / tap** anywhere to trigger an expanding rose-white ripple wave.
  - **Shortcuts**: `Space` pause/resume, `R` replay reveal, `S` save PNG.
- **Styles**: `Original Color`, `Classic White`, `Soft Rose`, `Neon Pink`, `Champagne Gold`.
- **Grid Styles**: `Proper ASCII` (uniform bold monospace on pure black) or `Halftone Size`.
- **Export**: **Copy .txt**, **Download .txt**, **Save PNG**, **Record Video**.
- You can also drag and drop **any other photo or video** onto the canvas anytime.

## Pre-Rendered Outputs (Ready to Share)

- [`her_eyes_iloveyou_color.png`](her_eyes_iloveyou_color.png) — 2000×930 vivid color proper ASCII on pure black
- [`her_eyes_iloveyou_classic.png`](her_eyes_iloveyou_classic.png) — 2000×930 classic white terminal ASCII on pure black
- [`her_eyes_iloveyou_rose.png`](her_eyes_iloveyou_rose.png) — 2000×930 soft romantic rose ASCII on pure black
- [`her_eyes_iloveyou.txt`](her_eyes_iloveyou.txt) — 140×32 plain-text copy-pasteable ASCII (for Notepad/chat)

## Python CLI Version (`iloveyou_eye.py`)

If you install Python and FFmpeg later:

```powershell
winget install Python.Python.3.12
winget install Gyan.FFmpeg
```

```powershell
pip install -r requirements.txt
python iloveyou_eye.py
python iloveyou_eye.py --style rose -o her_eyes_rose.png
python iloveyou_eye.py --style classic -o her_eyes_classic.png
```
