"""Build the FirstCall demo draft video (slideshow + narration).

Renders 7 dark-theme slides with Pillow, narrates each with gTTS,
assembles them with ffmpeg into demo/firstcall-demo-draft.mp4 (~1:40,
1280x720, H.264 + AAC).

This is a DRAFT for pacing/wording checks — real slides, real
narration, NOT a live-call recording. See demo/README.md and
shot-list-90s.md: the submission video must be re-shot with a real
Twilio call.

Needs (demo-only deps, not in requirements.txt):
    pip install gtts pillow
    ffmpeg on PATH

Run:  python demo/generate_video.py
"""
from __future__ import annotations

import json
import subprocess
import sys
import textwrap
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
DEMO = BASE / "demo"
WORK = DEMO / ".video-work"
OUT = DEMO / "firstcall-demo-draft.mp4"

W, H = 1280, 720
BG = (10, 15, 30)
CARD = (18, 26, 48)
INK = (238, 242, 255)
MUT = (154, 167, 199)
ACC = (91, 140, 255)
GOOD = (47, 191, 113)
WARN = (245, 166, 35)
BAD = (229, 72, 77)

# (title, body lines, narration) — narration mirrors shot-list-90s.md.
SLIDES = [
    ("FirstCall",
     ["The AI phone screener", "Twilio Voice AI Hackathon · Track 1",
      "ConversationRelay + Gemini"],
     "Hiring engineers means thirty-minute phone screens, and most of them "
     "end in a quick no. FirstCall does the first screen in eight minutes, "
     "by phone."),
    ("The call starts",
     ["Candidate dials in — FirstCall confirms the time and recording,",
     "then asks: walk me through an LLM product you built from zero to one."],
     "A candidate dials in. FirstCall confirms the time, confirms "
     "recording, and asks the first question: walk me through an LLM "
     "product you built from zero to one."),
    ("Strong answer? Harder follow-up.",
     ["▲ Harder follow-up:  If traffic doubled tomorrow, what breaks first,",
     "and what would you sacrifice to keep p95 under budget?",
     "Thin answer? A simpler rephrase instead."],
     "A strong answer earns a harder follow-up. A thin answer gets a "
     "simpler rephrase instead. The screen adapts while the call is still "
     "happening. It never just reads a script."),
    ("Red flags, live",
     ["⚠ Vague / filler language", "⚠ No numbers — no metric, no scale",
     "⚠ Dodged the question",
     "Every flag carries the exact transcript that triggered it."],
     "Thin, vague, or dodging answers are flagged live on the dashboard, "
     "with the exact transcript that triggered them. Nothing is a black "
     "box. The hiring manager sees why."),
    ("Scores and summary",
     ["4.5 / 5 — Strong yes", "Technical depth 4.5 · Problem-solving 4.3",
     "Communication 4.2 · Motivation 5.0",
     "Plus three next-step questions for the human interviewer."],
     "At hang-up, the hiring manager gets a scored summary. Four rubric "
     "dimensions, strengths, risks, and three questions to ask next, "
     "aimed at the weakest dimension."),
    ("It actually separates candidates",
     ["Maya Rao ............ 4.8 / 5 — Strong yes",
     "Jordan Lee .......... 3.0 / 5 — Yes",
     "Sam Patel ........... 1.4 / 5 — No",
     "Same five questions, hand-scored personas."],
     "And it separates candidates. On the same five questions, the strong "
     "persona scores 4.8, the average 3.0, the weak 1.4. The rubric is "
     "calibrated, not vibes."),
    ("FirstCall",
     ["The first screen, done by phone —",
     "so humans only spend time on the candidates worth meeting.",
     "github.com/chenhuiyu/firstcall-voice-screener"],
     "FirstCall. The first screen, done by phone, so humans only spend "
     "time on the candidates worth meeting."),
]


def _fonts():
    from PIL import ImageFont
    base = Path("/usr/share/fonts/truetype/dejavu")
    def f(name, size):
        try:
            return ImageFont.truetype(str(base / name), size)
        except OSError:
            return ImageFont.load_default()
    return {
        "title": f("DejaVuSans-Bold.ttf", 64),
        "body": f("DejaVuSans.ttf", 30),
        "small": f("DejaVuSans.ttf", 24),
    }


def render_slide(idx: int, title: str, lines: list[str]) -> Path:
    from PIL import Image, ImageDraw, ImageFont
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    fonts = _fonts()
    # Accent bar + title, shrinking the title until it fits clear of the
    # slide number at the right (long titles overflowed at 64pt).
    title_font = fonts["title"]
    for size in range(64, 36, -4):
        title_font = ImageFont.truetype(
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", size)
        if d.textlength(title, font=title_font) <= W - 240:
            break
    d.rectangle([0, 0, W, 10], fill=ACC)
    d.text((80, 90), title, font=title_font, fill=INK)
    # Slide number.
    d.text((W - 140, 110), f"{idx + 1} / {len(SLIDES)}",
           font=fonts["small"], fill=MUT)
    y = 230
    for line in lines:
        for wrapped in textwrap.wrap(line, width=52) or [""]:
            d.text((80, y), wrapped, font=fonts["body"], fill=INK)
            y += 48
        y += 14
    d.text((80, H - 60), "FirstCall · Twilio Voice AI Hackathon, Track 1",
           font=fonts["small"], fill=MUT)
    path = WORK / f"slide-{idx + 1}.png"
    img.save(path)
    return path


def narrate(idx: int, text: str) -> Path:
    from gtts import gTTS
    path = WORK / f"narr-{idx + 1}.mp3"
    gTTS(text=text, lang="en").save(str(path))
    return path


def probe_duration(path: Path) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "json", str(path)],
        capture_output=True, text=True, check=True)
    return float(json.loads(out.stdout)["format"]["duration"])


def main() -> None:
    WORK.mkdir(parents=True, exist_ok=True)
    segments = []
    total = 0.0
    for i, (title, lines, narration) in enumerate(SLIDES):
        slide = render_slide(i, title, lines)
        audio = narrate(i, narration)
        dur = max(probe_duration(audio) + 0.8, 8.0)
        total += dur
        seg = WORK / f"seg-{i + 1}.mp4"
        subprocess.run([
            "ffmpeg", "-y", "-v", "error",
            "-loop", "1", "-t", f"{dur:.2f}", "-i", str(slide),
            "-i", str(audio),
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-r", "30",
            "-c:a", "aac", "-shortest", str(seg),
        ], check=True)
        segments.append(seg)
        print(f"slide {i + 1}: {dur:.1f}s")
    concat = WORK / "concat.txt"
    concat.write_text("".join(f"file '{s}'\n" for s in segments),
                      encoding="utf-8")
    subprocess.run([
        "ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0",
        "-i", str(concat), "-c", "copy", str(OUT),
    ], check=True)
    info = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries",
         "stream=codec_type,width,height", "-show_entries",
         "format=duration", "-of", "json", str(OUT)],
        capture_output=True, text=True, check=True)
    print(f"wrote {OUT} ({OUT.stat().st_size // 1024} KB, "
          f"planned {total:.0f}s)")
    print(info.stdout.strip())


if __name__ == "__main__":
    main()
