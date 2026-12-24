#!/usr/bin/env python3
"""Render a photo or video using the letters of "ONLY MINE" to form the image.

Defaults are tuned for the landscape close-up eye photo.

Examples:
    python iloveyou_eye.py
    python iloveyou_eye.py --input "C:\\Users\\ADMIN\\Downloads\\her_eyes.mp4" --output her_eyes_onlymine.mp4
    python iloveyou_eye.py --style rose --glow 0.35
    python iloveyou_eye.py --style classic --mode uniform
    python iloveyou_eye.py --text "ONLY MINE " --preview preview.png

Needs:
    pip install -r requirements.txt
    FFmpeg installed and available on PATH (only needed for video output)
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

# ---------- DEFAULTS ----------
DEFAULT_INPUT = r"C:\Users\ADMIN\Downloads\WhatsApp Image 2026-12-24 at 23.23.20.jpeg"
DEFAULT_OUTPUT = "her_eyes_onlymine.png"
DEFAULT_TEXT = "ONLY MINE "
DEFAULT_COLS_VIDEO = 108    # 108 * 10 = 1080px wide exact on 1080x1920 vertical video
DEFAULT_COLS_IMAGE = 200    # crisp wide proper-ASCII grid for landscape eye photo
DEFAULT_CW, DEFAULT_CH = 10, 15
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".webp", ".tif", ".tiff"}
LEVELS = 10                 # luminance -> glyph weight levels
# ------------------------------

FONT_CANDIDATES = (
    "consolab.ttf",
    r"C:\Windows\Fonts\consolab.ttf",
    r"C:\Windows\Fonts\courbd.ttf",
    r"C:\Windows\Fonts\lucon.ttf",
    r"C:\Windows\Fonts\arialbd.ttf",
    "DejaVuSansMono-Bold.ttf",
    "LiberationMono-Bold.ttf",
    "Menlo.ttc",
    "cour.ttf",
)


def find_font_path() -> str | None:
    for candidate in FONT_CANDIDATES:
        try:
            ImageFont.truetype(candidate, 12)
            return candidate
        except OSError:
            continue
    return None


def load_font(font_path: str | None, size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    if font_path is not None:
        try:
            return ImageFont.truetype(font_path, max(1, size))
        except OSError:
            pass
    return ImageFont.load_default()


def build_atlas(
    phrase: str,
    cw: int,
    ch: int,
    levels: int = LEVELS,
    mode: str = "variable",
) -> tuple[np.ndarray, np.ndarray, str]:
    """Build a (num_unique_chars, levels, ch, cw) float32 glyph alpha atlas.

    Returns (atlas, phrase_char_ids, unique_chars).
    """
    if not phrase:
        raise ValueError("Text phrase cannot be empty.")

    unique_chars = "".join(dict.fromkeys(phrase))
    char_to_id = {c: i for i, c in enumerate(unique_chars)}
    phrase_ids = np.array([char_to_id[c] for c in phrase], dtype=np.int32)

    font_path = find_font_path()
    # Render at 2x supersampling then downsample for crisp anti-aliased letters
    ss = 2
    hi_w, hi_h = cw * ss, ch * ss
    atlas = np.zeros((len(unique_chars), levels, ch, cw), dtype=np.float32)

    for lvl in range(levels):
        # Leave level 0 empty so deep blacks (pupils, lashes) stay razor-sharp
        if lvl == 0:
            continue

        t = lvl / (levels - 1)  # in (0, 1]
        if mode == "uniform":
            # Consistent crisp letter size across all visible levels
            font_px = int(round(hi_h * 0.92))
            stroke_w = 0 if t < 0.72 else 1
            alpha_scale = 0.25 + 0.75 * (t ** 0.85)
        else:
            # Variable typographic halftone: thin/small in shadows, bold/full in highlights
            font_px = int(round(hi_h * (0.48 + 0.56 * t)))
            stroke_w = 0 if t < 0.55 else (1 if t < 0.85 else 2)
            alpha_scale = 0.42 + 0.58 * t

        font = load_font(font_path, font_px)

        for ci, ch_sym in enumerate(unique_chars):
            if ch_sym == " ":
                continue

            img = Image.new("L", (hi_w, hi_h), 0)
            draw = ImageDraw.Draw(img)
            bbox = draw.textbbox((0, 0), ch_sym, font=font, stroke_width=stroke_w)
            gw = bbox[2] - bbox[0]
            gh = bbox[3] - bbox[1]
            x = (hi_w - gw) / 2 - bbox[0]
            y = (hi_h - gh) / 2 - bbox[1]
            draw.text((x, y), ch_sym, fill=255, font=font, stroke_width=stroke_w)

            small = img.resize((cw, ch), resample=Image.Resampling.LANCZOS)
            arr = (np.asarray(small, dtype=np.float32) / 255.0) * alpha_scale
            atlas[ci, lvl] = np.clip(arr, 0.0, 1.0)

    return atlas, phrase_ids, unique_chars


def build_char_grid(rows: int, cols: int, phrase_ids: np.ndarray, stagger: int) -> np.ndarray:
    """Map every (row, col) cell to a character ID forming the repeating phrase."""
    n = len(phrase_ids)
    r = np.arange(rows, dtype=np.int32)[:, None]
    c = np.arange(cols, dtype=np.int32)[None, :]
    pos = (c + r * stagger) % n
    return phrase_ids[pos]


def stylize_colors(small_bgr: np.ndarray, lum_01: np.ndarray, style: str) -> np.ndarray:
    """Return float32 BGR cell colors in [0, 255] according to chosen style."""
    if style == "classic":
        # Pure ivory-white letters on black
        out = np.empty_like(small_bgr, dtype=np.float32)
        out[..., 0] = 242.0  # B
        out[..., 1] = 245.0  # G
        out[..., 2] = 255.0  # R
        return out

    if style == "rose":
        # Deep crimson -> romantic rose -> glowing pearl white
        t = lum_01[..., None]
        dark = np.array([45.0, 18.0, 110.0], dtype=np.float32)
        mid = np.array([150.0, 95.0, 255.0], dtype=np.float32)
        bright = np.array([240.0, 235.0, 255.0], dtype=np.float32)
        low_blend = dark + (mid - dark) * np.clip(t * 1.8, 0.0, 1.0)
        hi_blend = mid + (bright - mid) * np.clip((t - 0.55) / 0.45, 0.0, 1.0)
        rose = np.where(t < 0.55, low_blend, hi_blend)
        # Keep a hint of natural iris color so eye shade still peeks through
        hsv = cv2.cvtColor(small_bgr, cv2.COLOR_BGR2HSV).astype(np.float32)
        hsv[..., 1] = np.clip(hsv[..., 1] * 1.35, 0, 255)
        hsv[..., 2] = np.clip(hsv[..., 2] * 1.25 + 25, 0, 255)
        orig = cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2BGR).astype(np.float32)
        return rose * 0.72 + orig * 0.28

    if style == "gold":
        t = lum_01[..., None]
        dark = np.array([10.0, 35.0, 95.0], dtype=np.float32)
        mid = np.array([75.0, 185.0, 255.0], dtype=np.float32)
        bright = np.array([225.0, 248.0, 255.0], dtype=np.float32)
        return np.where(
            t < 0.6,
            dark + (mid - dark) * np.clip(t / 0.6, 0.0, 1.0),
            mid + (bright - mid) * np.clip((t - 0.6) / 0.4, 0.0, 1.0),
        )

    # Default "color": vibrant boosted original video colors
    hsv = cv2.cvtColor(small_bgr, cv2.COLOR_BGR2HSV).astype(np.float32)
    hsv[..., 1] = np.clip(hsv[..., 1] * 1.45, 0, 255)
    hsv[..., 2] = np.clip(hsv[..., 2] * 1.28 + 26, 0, 255)
    return cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2BGR).astype(np.float32)


def render_frame(
    frame_bgr: np.ndarray,
    atlas: np.ndarray,
    char_grid: np.ndarray,
    cols: int,
    rows: int,
    cw: int,
    ch: int,
    clahe: cv2.CLAHE,
    style: str,
    gamma: float,
    bg_alpha: float,
    glow: float,
) -> np.ndarray:
    small = cv2.resize(frame_bgr, (cols, rows), interpolation=cv2.INTER_AREA)

    # Local contrast enhancement brings out iris rings, eyelashes, and catchlights
    gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
    gray_eq = clahe.apply(gray)
    gray_mix = cv2.addWeighted(gray, 0.45, gray_eq, 0.55, 0)

    lum = np.clip(gray_mix.astype(np.float32) / 255.0, 0.0, 1.0)
    lum = np.power(lum, gamma)

    num_levels = atlas.shape[1]
    level_idx = np.clip((lum * num_levels).astype(np.int32), 0, num_levels - 1)

    mask = atlas[char_grid, level_idx]  # (rows, cols, ch, cw)
    mask = mask.transpose(0, 2, 1, 3).reshape(rows * ch, cols * cw, 1)

    colour_cells = stylize_colors(small, lum, style)
    # Luminance multiplier keeps highlights vivid and shadows crisp
    gain = (0.14 + 0.86 * lum)[..., None]
    colour_cells = np.clip(colour_cells * gain, 0.0, 255.0)

    big = np.repeat(np.repeat(colour_cells, ch, axis=0), cw, axis=1)
    effective_bg = 0.0 if style == "classic" else bg_alpha
    art = big * (effective_bg + (1.0 - effective_bg) * mask)

    if glow > 0.0:
        # Soft bloom on bright catchlights & letters
        blur = cv2.GaussianBlur(art, (0, 0), sigmaX=3.2, sigmaY=3.2)
        art = art + glow * blur

    return np.clip(art, 0, 255).astype(np.uint8)


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(
        description='Convert a photo or video so "ONLY MINE" letters form the eyes.'
    )
    p.add_argument("-i", "--input", default=DEFAULT_INPUT, help="Input image or video path")
    p.add_argument("-o", "--output", default=DEFAULT_OUTPUT, help="Output file path (.png/.jpg or .mp4)")
    p.add_argument("-t", "--text", default=DEFAULT_TEXT, help='Repeating phrase (default: "ONLY MINE ")')
    p.add_argument("--cols", type=int, default=None, help="Characters per row (auto: 160 for landscape, 108 for vertical)")
    p.add_argument("--cw", type=int, default=DEFAULT_CW, help="Cell width in pixels (default: 10)")
    p.add_argument("--ch", type=int, default=DEFAULT_CH, help="Cell height in pixels (default: 15)")
    p.add_argument(
        "--style",
        choices=("color", "rose", "gold", "classic"),
        default="color",
        help="Color palette style (default: color)",
    )
    p.add_argument(
        "--mode",
        choices=("variable", "uniform"),
        default="uniform",
        help="uniform: proper crisp monospace ASCII; variable: bold/larger letters in highlights (default: uniform)",
    )
    p.add_argument(
        "--stagger",
        type=int,
        default=3,
        help="Character offset per row to avoid vertical stripes (0 for straight columns; default: 3)",
    )
    p.add_argument("--gamma", type=float, default=0.90, help="Brightness gamma (<1 brighter; default: 0.90)")
    p.add_argument("--bg", type=float, default=0.0, help="Subtle color tint behind letters (0 = pure black ASCII; default: 0.0)")
    p.add_argument("--glow", type=float, default=0.0, help="Soft bloom on bright letters (0..1; default: 0.0)")
    p.add_argument("--contrast", type=float, default=2.2, help="CLAHE local contrast clip limit (default: 2.2)")
    p.add_argument("--crf", type=int, default=20, help="H.264 quality (lower = sharper; default: 20)")
    p.add_argument(
        "--preview",
        default=None,
        help="Optional PNG path to save a preview frame from the middle of the video",
    )
    return p.parse_args()


def main() -> None:
    args = parse_args()

    input_path = Path(args.input)
    if not input_path.is_file():
        raise SystemExit(f"Cannot find input file: {input_path}")

    is_image = input_path.suffix.lower() in IMAGE_EXTS

    if is_image:
        frame = cv2.imread(str(input_path), cv2.IMREAD_COLOR)
        if frame is None:
            raise SystemExit(f"Cannot read image: {input_path}")
        h, w = frame.shape[:2]
        default_cols = DEFAULT_COLS_IMAGE if w >= h else DEFAULT_COLS_VIDEO
        cols = max(20, args.cols if args.cols is not None else default_cols)
        cw, ch = max(4, args.cw), max(6, args.ch)
        rows = max(1, round(cols * (h / w) * (cw / ch)))

        clahe = cv2.createCLAHE(clipLimit=max(0.1, args.contrast), tileGridSize=(8, 8))
        atlas, phrase_ids, unique_chars = build_atlas(
            phrase=args.text,
            cw=cw,
            ch=ch,
            levels=LEVELS,
            mode=args.mode,
        )
        char_grid = build_char_grid(rows, cols, phrase_ids, args.stagger)

        out_path = args.preview or args.output
        if Path(out_path).suffix.lower() not in IMAGE_EXTS:
            out_path = str(Path(out_path).with_suffix(".png"))

        print(f"Input   : {input_path} ({w}x{h}, image)")
        print(f"Grid    : {cols}x{rows} cells ({cw}x{ch}px) -> output {cols * cw}x{rows * ch}")
        print(f"Phrase  : {args.text!r} ({len(unique_chars)} unique glyphs), style={args.style}, mode={args.mode}")

        art = render_frame(
            frame, atlas, char_grid, cols, rows, cw, ch,
            clahe, args.style, args.gamma, args.bg, args.glow,
        )
        if not cv2.imwrite(out_path, art):
            raise SystemExit(f"Failed to save image: {out_path}")
        print(f"Done! Saved image -> {out_path} ({art.shape[1]}x{art.shape[0]})")
        return

    cap = cv2.VideoCapture(str(input_path))
    if not cap.isOpened():
        raise SystemExit(f"Cannot open video: {input_path}")

    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    ok, frame = cap.read()
    if not ok:
        raise SystemExit("No frames found in input video.")

    h, w = frame.shape[:2]
    default_cols = DEFAULT_COLS_IMAGE if w >= h else DEFAULT_COLS_VIDEO
    cols = max(20, args.cols if args.cols is not None else default_cols)
    cw, ch = max(4, args.cw), max(6, args.ch)
    rows = max(1, round(cols * (h / w) * (cw / ch)))

    out_w = cols * cw
    out_h = rows * ch
    pad_w = out_w % 2
    pad_h = out_h % 2
    enc_w = out_w + pad_w
    enc_h = out_h + pad_h

    clahe = cv2.createCLAHE(clipLimit=max(0.1, args.contrast), tileGridSize=(8, 8))
    atlas, phrase_ids, unique_chars = build_atlas(
        phrase=args.text,
        cw=cw,
        ch=ch,
        levels=LEVELS,
        mode=args.mode,
    )
    char_grid = build_char_grid(rows, cols, phrase_ids, args.stagger)

    print(f"Input   : {input_path} ({w}x{h}, {fps:.2f} fps, {total_frames or '?'} frames)")
    print(f"Grid    : {cols}x{rows} cells ({cw}x{ch}px) -> output {enc_w}x{enc_h}")
    print(f"Phrase  : {args.text!r} ({len(unique_chars)} unique glyphs), style={args.style}, mode={args.mode}")

    # Optional single-frame preview mode
    if args.preview:
        target_idx = max(0, total_frames // 2) if total_frames > 0 else 0
        if target_idx > 0:
            cap.set(cv2.CAP_PROP_POS_FRAMES, target_idx)
            ok_p, frame_p = cap.read()
            if ok_p:
                frame = frame_p
        art = render_frame(
            frame, atlas, char_grid, cols, rows, cw, ch,
            clahe, args.style, args.gamma, args.bg, args.glow,
        )
        cv2.imwrite(args.preview, art)
        cap.release()
        print(f"Saved preview frame -> {args.preview}")
        return

    if shutil.which("ffmpeg") is None:
        cap.release()
        raise SystemExit(
            "ffmpeg was not found on PATH.\n"
            "Install it on Windows with:  winget install Gyan.FFmpeg\n"
            "Then reopen your terminal and run this script again."
        )

    out_video = args.output
    if Path(out_video).suffix.lower() in IMAGE_EXTS:
        out_video = str(Path(out_video).with_suffix(".mp4"))

    cmd = [
        "ffmpeg", "-y", "-loglevel", "error",
        "-f", "rawvideo", "-pix_fmt", "bgr24",
        "-s", f"{enc_w}x{enc_h}", "-r", f"{fps:.6f}", "-i", "-",
        "-i", str(input_path),
        "-map", "0:v", "-map", "1:a?",
        "-c:v", "libx264", "-crf", str(args.crf), "-preset", "medium", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", "-shortest",
        str(out_video),
    ]

    ff = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    assert ff.stdin is not None

    n = 0
    try:
        while ok:
            art = render_frame(
                frame, atlas, char_grid, cols, rows, cw, ch,
                clahe, args.style, args.gamma, args.bg, args.glow,
            )
            if pad_w or pad_h:
                art = cv2.copyMakeBorder(art, 0, pad_h, 0, pad_w, cv2.BORDER_CONSTANT)
            ff.stdin.write(art.tobytes())
            n += 1
            if n % 30 == 0:
                if total_frames > 0:
                    pct = min(100.0, n / total_frames * 100.0)
                    print(f"\rRendering: {n}/{total_frames} frames ({pct:.1f}%)", end="", flush=True)
                else:
                    print(f"\rRendering: {n} frames", end="", flush=True)
            ok, frame = cap.read()
    finally:
        cap.release()
        ff.stdin.close()

    rc = ff.wait()
    print()
    if rc != 0:
        raise SystemExit(f"ffmpeg failed with exit code {rc}")

    print(f"Done! {n} frames -> {out_video} ({enc_w}x{enc_h})")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nCancelled.")
        sys.exit(130)
