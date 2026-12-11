#!/usr/bin/env python3
"""Build the PULSE demo video (<=3 min) + README screenshots.

Runs the agent LIVE (real CoinGecko + Solana RPC output), then renders
a terminal-style video frame by frame with PIL and assembles with ffmpeg.

Usage: python3 demo/make_video.py
Output: demo/pulse-demo.mp4, docs/screenshot-*.png
"""
import glob
import os
import subprocess
import sys
import textwrap

from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FRAMES = os.path.join(ROOT, "demo", "frames")
DOCS = os.path.join(ROOT, "docs")
VIDEO = os.path.join(ROOT, "demo", "pulse-demo.mp4")

W, H = 1280, 720
FPS = 12
BG = (13, 17, 23)
FG = (230, 237, 243)
GREEN = (63, 185, 80)
AMBER = (210, 153, 34)
RED = (248, 81, 73)
DIM = (139, 148, 158)
ACCENT = (88, 166, 255)

MONO = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"
MONO_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"
SANS_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"


def font(path, size):
    return ImageFont.truetype(path, size)


def run_agent(args):
    """Run the agent live; return stdout text."""
    proc = subprocess.run(
        [sys.executable, "agent.py"] + args,
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=300,
    )
    return proc.stdout + proc.stderr


def blank():
    return Image.new("RGB", (W, H), BG)


def draw_terminal_base(draw):
    draw.rounded_rectangle([24, 24, W - 24, H - 24], radius=12, outline=(48, 54, 61), width=2)
    draw.ellipse([48, 42, 60, 54], fill=(255, 95, 86))
    draw.ellipse([68, 42, 80, 54], fill=(255, 189, 46))
    draw.ellipse([88, 42, 100, 54], fill=(39, 201, 63))
    draw.text((116, 36), "pulse — zsh", font=font(MONO, 16), fill=DIM)


def render_terminal(lines):
    """lines: list of (text, color). Returns an Image."""
    img = blank()
    draw = ImageDraw.Draw(img)
    draw_terminal_base(draw)
    f = font(MONO, 19)
    y = 72
    for text, color in lines:
        for chunk in textwrap.wrap(text, width=96, replace_whitespace=False,
                                   drop_whitespace=False) or [""]:
            draw.text((48, y), chunk, font=f, fill=color)
            y += 26
            if y > H - 60:
                return img
    return img


def render_title(lines, accent_line=None):
    img = blank()
    draw = ImageDraw.Draw(img)
    draw.text((80, 190), "PULSE", font=font(SANS_BOLD, 150), fill=ACCENT)
    y = 370
    for text in lines:
        draw.text((84, y), text, font=font(MONO, 26), fill=FG)
        y += 44
    if accent_line:
        draw.text((84, y + 10), accent_line, font=font(MONO, 22), fill=GREEN)
    return img


def clean(text):
    repl = {"🟢": "", "🟡": "", "🔴": "", "✅": "[ok]",
            "⚠️": "[!]", "ℹ️": "[i]", "⚪": ""}
    for k, v in repl.items():
        text = text.replace(k, v)
    return text.replace("**", "")


def render_report_card(md_path):
    """Render the report as a document card (bottom line + movers)."""
    with open(md_path) as f:
        text = f.read()
    img = blank()
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle([60, 40, W - 60, H - 40], radius=12, outline=(48, 54, 61), width=2)
    f_title = font(SANS_BOLD, 28)
    f_body = font(MONO, 17)
    f_head = font(MONO_BOLD, 18)
    lines = []
    in_movers = False
    for raw in text.splitlines():
        if raw.startswith("# "):
            lines.append(("TITLE", clean(raw[2:])))
        elif raw.startswith("## Bottom line"):
            lines.append(("HEAD", "Bottom line"))
        elif raw.startswith("## 3."):
            in_movers = True
            lines.append(("HEAD", "Biggest movers — Solana ecosystem"))
        elif raw.startswith("## 4."):
            break
        elif raw.startswith("## "):
            in_movers = False
        elif raw.startswith("### Top gainers"):
            lines.append(("SUB", "Top gainers (24h)"))
        elif raw.startswith("### Top losers"):
            lines.append(("SUB", "Top losers (24h)"))
        elif re_match := (raw[:2] == "1." or raw[:2] in ("2.", "3.", "4.", "5.", "6.")):
            lines.append(("TAKE", clean(raw)))
        elif in_movers and raw.startswith("| ") and "---" not in raw and "Coin" not in raw:
            cells = [c.strip() for c in raw.strip("|").split("|")]
            name = cells[0].split("]")[0].lstrip("[") if "]" in cells[0] else cells[0]
            lines.append(("ROW", f"{name[:28]:<28} {cells[2]:>7}  {cells[6]}"))
        if len(lines) >= 22:
            break
    y = 66
    for kind, raw in lines:
        if kind == "TITLE":
            draw.text((90, y), raw, font=f_title, fill=FG)
            y += 50
        elif kind == "HEAD":
            draw.text((90, y), raw, font=f_head, fill=ACCENT)
            y += 34
        elif kind == "SUB":
            draw.text((90, y), raw, font=f_head, fill=DIM)
            y += 32
        elif kind == "TAKE":
            color = RED if "risk-off" in raw or "weakness" in raw else FG
            for chunk in textwrap.wrap(raw, width=98):
                draw.text((90, y), chunk, font=f_body, fill=color)
                y += 25
            y += 4
        elif kind == "ROW":
            import re as _re
            m_pct = _re.search(r"([+-]\d+\.\d+%)", raw)
            color = GREEN if (m_pct and m_pct.group(1).startswith("+")) else RED
            draw.text((90, y), raw, font=f_body, fill=color)
            y += 25
        if y > H - 70:
            break
    return img


def frames_for_terminal_output(cmd, output, hold_frames=6):
    """Frames: type the command, then reveal output line by line."""
    frames = []
    shown = []
    full = f"$ {cmd}"
    for i in range(1, len(full) + 1, 3):
        frames.append(render_terminal([(full[:i] + "▌", GREEN)]))
    frames.append(render_terminal([(full, GREEN)]))
    shown.append((full, GREEN))
    for line in output.splitlines():
        if not line.strip():
            continue
        color = GREEN if line.startswith("[") else FG
        shown.append((line, color))
        for _ in range(hold_frames):
            frames.append(render_terminal(list(shown)))
    for _ in range(24):
        frames.append(render_terminal(list(shown)))
    return frames


def hold(img, seconds):
    return [img] * int(seconds * FPS)


def main():
    os.makedirs(FRAMES, exist_ok=True)
    os.makedirs(DOCS, exist_ok=True)
    print("== running PULSE live ==")
    out = run_agent([])
    print(out)
    md_files = sorted(glob.glob(os.path.join(ROOT, "reports", "pulse-*.md")))
    md_path = md_files[-1]
    print("report:", md_path)

    frames = []
    # 1. Title card
    frames += hold(render_title(
        ["Solana Market Data-Story Agent",
         "Live CoinGecko data  •  Solana on-chain cross-check"],
        "CoinGecko x Superteam  —  Long Tail: Analytics, Data & Media"), 4)
    # 2. Live run
    frames += frames_for_terminal_output("python3 agent.py", out)
    # 3. Report card
    report_img = render_report_card(md_path)
    frames += hold(report_img, 12)
    # 4. End card
    frames += hold(render_title(
        ["One command. One data story."],
        "github.com/BangkitNovendy11  •  PULSE — insight, not just numbers"), 5)

    print(f"rendering {len(frames)} frames ...")
    for i, img in enumerate(frames):
        img.save(os.path.join(FRAMES, f"frame_{i:04d}.png"))
    # Screenshots for README
    term_img = render_terminal([(f"$ python3 agent.py", GREEN)] +
                               [(l, GREEN if l.startswith("[") else FG)
                                for l in out.splitlines() if l.strip()])
    term_img.save(os.path.join(DOCS, "screenshot-terminal.png"))
    report_img.save(os.path.join(DOCS, "screenshot-report.png"))

    print("assembling video with ffmpeg ...")
    subprocess.run([
        "ffmpeg", "-y", "-framerate", str(FPS),
        "-i", os.path.join(FRAMES, "frame_%04d.png"),
        "-c:v", "libx264", "-pix_fmt", "yuv420p",
        "-movflags", "+faststart", VIDEO,
    ], check=True, capture_output=True)
    for f in os.listdir(FRAMES):
        os.remove(os.path.join(FRAMES, f))
    os.rmdir(FRAMES)
    dur = len(frames) / FPS
    print(f"done: {VIDEO} ({dur:.0f}s, {len(frames)} frames)")
    print(f"screenshots in {DOCS}")


if __name__ == "__main__":
    main()
