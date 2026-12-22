"""Build the SolveOnce demo video (docs/SolveOnce_Demo.mp4, 1920x1080, < 5 min).

Pipeline:
  1. Render selected deck slides from docs/SolveOnce_Presentation.pdf to 1920x1080 PNGs.
  2. Frame the live app screenshots on the deck background.
  3. Synthesise narration with edge-tts (Microsoft neural voices; needs internet).
  4. Encode each scene with ffmpeg (gentle Ken Burns zoom + narration) and concat.

Requirements: ffmpeg + ffprobe on PATH, `pip install edge-tts pymupdf pillow`, Node not needed.
Run from the repository root:  python scripts/build_video.py
"""
from __future__ import annotations

import asyncio
import hashlib
import shutil
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter
import pymupdf

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
SHOTS = DOCS / "screenshots"
PDF = DOCS / "SolveOnce_Presentation.pdf"
BUILD = ROOT / "demo_build" / "video"
OUT = DOCS / "SolveOnce_Demo.mp4"

W, H = 1920, 1080
FPS = 30
VOICE = "en-US-GuyNeural"
RATE = "+6%"
GAP = 0.85  # seconds of silence after each narration

BG = (11, 9, 24)
STROKE = (74, 62, 143)


def need(tool: str) -> None:
    if shutil.which(tool) is None:
        sys.exit(f"Missing required tool on PATH: {tool}")


# ------------------------------------------------------------------ visuals
def render_slides() -> None:
    doc = pymupdf.open(PDF)
    for i, page in enumerate(doc, start=1):
        out = BUILD / f"slide_{i:02d}.png"
        if not out.exists() or out.stat().st_mtime < PDF.stat().st_mtime:
            pix = page.get_pixmap(dpi=144)  # 960x540 pt @144dpi -> 1920x1080
            pix.save(out)


def _glow(img: Image.Image, box: tuple[int, int, int, int], color: tuple[int, int, int], alpha: int, blur: int) -> None:
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.ellipse(box, fill=color + (alpha,))
    layer = layer.filter(ImageFilter.GaussianBlur(blur))
    img.alpha_composite(layer)


def _rounded_mask(size: tuple[int, int], radius: int) -> Image.Image:
    ss = 2
    m = Image.new("L", (size[0] * ss, size[1] * ss), 0)
    d = ImageDraw.Draw(m)
    d.rounded_rectangle((0, 0, size[0] * ss - 1, size[1] * ss - 1), radius=radius * ss, fill=255)
    return m.resize(size, Image.LANCZOS)


def frame_screenshot(src: Path, out: Path, label: str = "") -> None:
    """Place a 16:10 app screenshot on the brand background with rounded corners and shadow."""
    base = Image.new("RGBA", (W, H), BG + (255,))
    _glow(base, (-300, -420, 900, 380), (139, 108, 255), 70, 220)
    _glow(base, (W - 420, H - 260, W + 420, H + 420), (103, 232, 249), 34, 220)

    shot = Image.open(src).convert("RGB")
    max_w, max_h = 1650, 930
    scale = min(max_w / shot.width, max_h / shot.height)
    sw, sh = int(shot.width * scale), int(shot.height * scale)
    shot = shot.resize((sw, sh), Image.LANCZOS)
    x, y = (W - sw) // 2, (H - sh) // 2 + 34
    radius = 20
    mask = _rounded_mask((sw, sh), radius)

    # soft shadow
    shadow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow)
    sd.rounded_rectangle((x + 6, y + 18, x + sw - 6, y + sh + 18), radius=radius + 6, fill=(0, 0, 0, 170))
    shadow = shadow.filter(ImageFilter.GaussianBlur(26))
    base.alpha_composite(shadow)

    base.paste(shot, (x, y), mask)
    d = ImageDraw.Draw(base)
    d.rounded_rectangle((x, y, x + sw - 1, y + sh - 1), radius=radius, outline=STROKE + (255,), width=2)

    if label:
        font = None
        for f in (r"C:\Windows\Fonts\seguisb.ttf", r"C:\Windows\Fonts\segoeuib.ttf"):
            if Path(f).exists():
                from PIL import ImageFont
                font = ImageFont.truetype(f, 22)
                break
        if font is not None:
            tw = d.textlength(label, font=font)
            lx, ly = x + 22, y - 40
            d.rounded_rectangle((lx, ly, lx + tw + 34, ly + 38), radius=19, fill=(35, 43, 20, 255), outline=(200, 255, 77, 200), width=2)
            d.text((lx + 17, ly + 6), label, font=font, fill=(200, 255, 77, 255))
    base.convert("RGB").save(out)


# ------------------------------------------------------------------ narration
SCENES = [
    # id, visual (slide_NN.png | screenshot name), zoom rate, label, narration
    dict(
        id="s01_title", visual="slide_01.png", zoom=0.00010, label="",
        text=(
            "Support agents solve the same problems again and again. Every ticket starts from zero. "
            "SolveOnce fixes that: a multi-agent support desk that remembers, built on Meko, for ContextCon 2027, "
            "Theme Two — Agentic Support."
        ),
    ),
    dict(
        id="s02_problem", visual="slide_02.png", zoom=0.00010, label="",
        text=(
            "Today, when a ticket arrives, an agent loads the entire knowledge base, runs every diagnostic, and "
            "writes a fix from scratch. In our baseline that costs about seven steps and eighty-three hundred tokens, "
            "every single time. The next customer with the same issue triggers the exact same work, because what "
            "was learned never leaves the ticket thread."
        ),
    ),
    dict(
        id="s03_architecture", visual="slide_03.png", zoom=0.00010, label="",
        text=(
            "SolveOnce separates solving from learning. A triage agent classifies the ticket and searches Meko "
            "shared context before doing any work. A resolver agent either reuses a verified fix from memory, or runs "
            "diagnostics to build a new one. Every new learning waits for human approval. Then a curator agent saves "
            "it to Meko shared memory, along with the conversation trace and token usage."
        ),
    ),
    dict(
        id="s04_meko", visual="slide_04.png", zoom=0.00010, label="",
        text=(
            "Meko is the single context layer. SolveOnce calls context search on every ticket, memory add after "
            "approval, stores each ticket as a Meko conversation with reasoning, plan and token usage, and ingests "
            "the seven knowledge documents through the Datapack REST interface. With a Meko API key, these calls go "
            "straight to Meko Cloud. In this recording, the app runs on the bundled Meko-compatible local mirror, so "
            "the demo is reproducible without spending quota — and the sidebar always shows which mode is active."
        ),
    ),
    dict(
        id="s05_dashboard", visual="dashboard.png", zoom=0.00004, label="Dashboard · live app",
        text=(
            "Here is the live app. The dashboard summarises the benchmark: twenty out of twenty repeat tickets "
            "resolved from memory, eighty percent fewer tokens on repeats, and the same thirty-two out of thirty-two "
            "resolution quality."
        ),
    ),
    dict(
        id="s06_cold_pending", visual="solve_cold_pending.png", zoom=0.00005, label="Solve Ticket · TCK-1001 · cold path, awaiting approval",
        text=(
            "Let's solve a cold ticket. Ticket 1001 is an SSO login loop from Northstar Freight. Triage classifies it "
            "as an SSO issue and searches Meko. No verified memory exists yet, so the resolver retrieves four relevant "
            "knowledge chunks, runs three diagnostics, and composes a grounded reply — eight steps and about "
            "twenty-seven hundred tokens. Because human approval is on, nothing is saved yet."
        ),
    ),
    dict(
        id="s07_cold_saved", visual="solve_cold.png", zoom=0.00005, label="Approved · new learning saved to Meko",
        text=(
            "A reviewer inspects the reasoning and the proposed memory. On approval, the curator writes it to Meko "
            "with memory add, saves the ticket turn with reasoning and plan in a Meko conversation, and records token "
            "usage. That is eleven steps for the first occurrence — the one-time investment."
        ),
    ),
    dict(
        id="s08_warm_reuse", visual="solve_warm.png", zoom=0.00005, label="Solve Ticket · TCK-1013 · repeat ticket reuses verified memory",
        text=(
            "Now ticket 1013. Different customer, Helio Energy, paraphrased subject — same issue family. This time, "
            "Meko context search returns the verified memory written for Northstar's ticket. The resolver reuses it, "
            "skips all three diagnostics, and replies in six steps and about seventeen hundred tokens. No new approval "
            "is needed, because this fix was already verified by a human."
        ),
    ),
    dict(
        id="s09_traces", visual="slide_09.png", zoom=0.00010, label="",
        text=(
            "Every learning is inspectable, and every step is traced: which agent ran, which tool it called, what it "
            "retrieved, and how many tokens it spent. Memory and Learnings shows what Meko now knows, and who "
            "approved it."
        ),
    ),
    dict(
        id="s10_benchmark", visual="slide_08.png", zoom=0.00010, label="",
        text=(
            "Across the full synthetic queue of thirty-two tickets, baseline resolves all thirty-two, and so does "
            "SolveOnce — at eighty percent lower token cost on repeat tickets. Agent steps on repeats drop from seven "
            "to six; and compared with SolveOnce's own first-time tickets, repeats use forty-four percent fewer tokens "
            "and forty-six percent fewer steps. First occurrences cost more steps because they persist the learning to "
            "Meko; every repeat then pays that investment back."
        ),
    ),
    dict(
        id="s11_closing", visual="slide_10.png", zoom=0.00010, label="",
        text=(
            "Everything is reproducible locally: the synthetic dataset of thirty-two tickets, the benchmark, and nine "
            "passing tests. The code, deck and setup instructions are on GitHub. Solve once. Remember forever."
        ),
    ),
]


async def _tts(text: str, out: Path, voice: str, rate: str) -> None:
    import edge_tts

    comm = edge_tts.Communicate(text, voice, rate=rate)
    await comm.save(str(out))


def synth_voice(scene: dict) -> Path:
    key = hashlib.sha1(f"{VOICE}|{RATE}|{scene['text']}".encode("utf-8")).hexdigest()[:12]
    mp3 = BUILD / f"{scene['id']}_{key}.mp3"
    if not mp3.exists() or mp3.stat().st_size < 1000:
        asyncio.run(_tts(scene["text"], mp3, VOICE, RATE))
    return mp3


def probe_duration(path: Path) -> float:
    out = subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(path)],
        text=True,
    )
    return float(out.strip())


# ------------------------------------------------------------------ encoding
def build_scene(scene: dict, img: Path, mp3: Path, rate: float) -> tuple[Path, float]:
    audio = probe_duration(mp3)
    dur = audio + GAP
    frames = int(round(dur * FPS))
    out = BUILD / f"{scene['id']}.mp4"
    fade_out = 0.35
    # Upscale to 4K then slowly zoom for a gentle Ken Burns motion at 1080p.
    vf = (
        f"[0:v]scale=3840:2160:flags=lanczos,"
        f"zoompan=z='min(1+{rate}*on,1.12)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s={W}x{H}:fps={FPS},"
        f"fade=t=in:st=0:d=0.25,fade=t=out:st={max(dur - fade_out, 0):.3f}:d={fade_out},format=yuv420p[v];"
        f"[1:a]aresample=48000,apad=pad_dur={GAP + 0.5:.2f},afade=t=out:st={max(audio - 0.05, 0):.3f}:d=0.05[a]"
    )
    cmd = [
        "ffmpeg", "-y", "-loglevel", "error",
        "-i", str(img),
        "-i", str(mp3),
        "-filter_complex", vf,
        "-map", "[v]", "-map", "[a]",
        "-t", f"{dur:.3f}",
        "-r", str(FPS),
        "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-ac", "2",
        "-movflags", "+faststart",
        str(out),
    ]
    subprocess.run(cmd, check=True)
    return out, dur


def main() -> None:
    need("ffmpeg")
    need("ffprobe")
    BUILD.mkdir(parents=True, exist_ok=True)
    (BUILD / "frames").mkdir(exist_ok=True)
    if not PDF.exists():
        sys.exit("docs/SolveOnce_Presentation.pdf missing — run scripts/build_deck.py first.")

    print("Rendering deck slides…")
    render_slides()

    print("Framing screenshots…")
    for scene in SCENES:
        vis = scene["visual"]
        if vis.startswith("slide_"):
            scene["img"] = BUILD / vis
        else:
            framed = BUILD / "frames" / (Path(vis).stem + "_framed.png")
            if not framed.exists() or framed.stat().st_mtime < (SHOTS / vis).stat().st_mtime:
                frame_screenshot(SHOTS / vis, framed, scene["label"])
            scene["img"] = framed

    print("Synthesising narration with edge-tts…")
    for i, scene in enumerate(SCENES, 1):
        scene["mp3"] = synth_voice(scene)
        print(f"  [{i:02d}/{len(SCENES)}] {scene['id']}: {probe_duration(scene['mp3']):.1f}s audio")

    print("Encoding scenes with ffmpeg…")
    parts: list[Path] = []
    total = 0.0
    for i, scene in enumerate(SCENES, 1):
        mp4, dur = build_scene(scene, scene["img"], scene["mp3"], scene["zoom"])
        parts.append(mp4)
        total += dur
        print(f"  [{i:02d}/{len(SCENES)}] {mp4.name}: {dur:.1f}s (running total {total:.0f}s)")

    concat_list = BUILD / "concat.txt"
    concat_list.write_text("".join(f"file '{p.as_posix()}'\n" for p in parts), encoding="utf-8")
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(concat_list),
         "-c", "copy", "-movflags", "+faststart", str(OUT)],
        check=True,
    )
    final = probe_duration(OUT)
    print(f"\nwrote {OUT} ({OUT.stat().st_size / 1_000_000:.1f} MB, {final:.0f}s = {final / 60:.2f} min)")


if __name__ == "__main__":
    main()
