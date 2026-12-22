"""Build the SolveOnce pitch deck (docs/SolveOnce_Presentation.pdf).

Pure reportlab + Pillow; no external services. Run from the repo root:

    python scripts/build_deck.py

Slides are 16:9 (960 x 540 pt) in the app's dark purple / lime theme.
"""
from __future__ import annotations

import json
from pathlib import Path

from PIL import Image as PILImage
from reportlab.lib.colors import HexColor, Color
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
SHOTS = DOCS / "screenshots"
BUILD = ROOT / "demo_build" / "deck"
BUILD.mkdir(parents=True, exist_ok=True)
OUT = DOCS / "SolveOnce_Presentation.pdf"

W, H = 960, 540
TOTAL = 10

# ------------------------------------------------------------------ fonts/fonts
FONT_DIR = Path(r"C:\Windows\Fonts")


def _register() -> None:
    fonts = {
        "Segoe": ("segoeui.ttf",),
        "Segoe-Bold": ("segoeuib.ttf",),
        "Segoe-Semi": ("seguisb.ttf", "segoeuib.ttf"),
        "Mono": ("consola.ttf",),
    }
    fallback = Path(pdfmetrics.__file__).parent / "fonts"
    for name, files in fonts.items():
        for fname in files:
            p = FONT_DIR / fname
            if not p.exists():
                p = fallback / ("VeraMono.ttf" if name == "Mono" else "Vera.ttf")
            if p.exists():
                pdfmetrics.registerFont(TTFont(name, str(p)))
                break


_register()

# ------------------------------------------------------------------ palette
BG = HexColor("#0B0918")
PANEL = HexColor("#15112C")
PANEL2 = HexColor("#1C1739")
STROKE = HexColor("#2E2759")
STROKE2 = HexColor("#3D3475")
TEXT = HexColor("#F5F2FF")
MUTED = HexColor("#A9A3C9")
DIM = HexColor("#7C769C")
LIME = HexColor("#C8FF4D")
LIME_DIM = HexColor("#9CCB3B")
LILAC = HexColor("#A78BFA")
PURPLE = HexColor("#8B6CFF")
PURPLE_BAR = HexColor("#6A5ACD")
CYAN = HexColor("#67E8F9")
AMBER = HexColor("#F5B84B")
PINK = HexColor("#F472B6")
GREEN = HexColor("#86EFAC")
LIME_BG = HexColor("#232B14")
PURPLE_BG = HexColor("#241C4A")
CYAN_BG = HexColor("#122C36")
AMBER_BG = HexColor("#33270F")
RED_BG = HexColor("#3A1722")
PINK_BG = HexColor("#33182B")


# ------------------------------------------------------------------ primitives
def wrap(text: str, font: str, size: float, maxw: float) -> list[str]:
    lines: list[str] = []
    for para in text.split("\n"):
        if not para.strip():
            lines.append("")
            continue
        words = para.split()
        cur = ""
        for word in words:
            trial = (cur + " " + word).strip()
            if pdfmetrics.stringWidth(trial, font, size) <= maxw or not cur:
                cur = trial
            else:
                lines.append(cur)
                cur = word
        if cur:
            lines.append(cur)
    return lines


def text(c: canvas.Canvas, x: float, y: float, s: str, font: str = "Segoe", size: float = 11,
         color: Color = TEXT, maxw: float = 400, leading: float | None = None,
         align: str = "left") -> float:
    """Draw wrapped text with `y` as the TOP of the block. Returns the new top y."""
    lead = leading or size * 1.42
    c.setFont(font, size)
    for line in wrap(s, font, size, maxw):
        if align == "center":
            c.drawCentredString(x, y - size, line)
        elif align == "right":
            c.drawRightString(x, y - size, line)
        else:
            c.drawString(x, y - size, line)
        y -= lead
    return y


def card(c: canvas.Canvas, x: float, y: float, w: float, h: float, fill: Color = PANEL,
         stroke: Color | None = STROKE, r: float = 10, lw: float = 0.9) -> None:
    c.saveState()
    c.setFillColor(fill)
    if stroke is not None:
        c.setStrokeColor(stroke)
        c.setLineWidth(lw)
    c.roundRect(x, y, w, h, r, stroke=1 if stroke is not None else 0, fill=1)
    c.restoreState()


def pill(c: canvas.Canvas, x: float, y_top: float, label: str, fg: Color = LIME, bg: Color = LIME_BG,
         size: float = 7.4, h: float = 17, padx: float = 7, font: str = "Segoe-Bold") -> float:
    w = pdfmetrics.stringWidth(label, font, size) + padx * 2
    c.setFillColor(bg)
    c.roundRect(x, y_top - h, w, h, h / 2, stroke=0, fill=1)
    c.setFillColor(fg)
    c.setFont(font, size)
    c.drawString(x + padx, y_top - h + 5.3, label)
    return w


def bg(c: canvas.Canvas, n: int) -> None:
    c.setFillColor(BG)
    c.rect(0, 0, W, H, stroke=0, fill=1)
    c.saveState()
    c.setFillColor(PURPLE)
    c.setFillAlpha(0.14)
    c.circle(70, 580, 220, stroke=0, fill=1)
    c.setFillColor(CYAN)
    c.setFillAlpha(0.07)
    c.circle(930, -40, 200, stroke=0, fill=1)
    c.restoreState()
    c.setStrokeColor(HexColor("#221C45"))
    c.setLineWidth(0.6)
    c.line(0, 30, W, 30)
    c.setFillColor(DIM)
    c.setFont("Segoe", 7.3)
    c.drawString(40, 15, "SolveOnce · Never solve the same ticket twice")
    c.drawRightString(W - 40, 15, f"ContextCon 2027 · Theme 2 — Agentic Support · Built on Meko   |   {n:02d} / {TOTAL:02d}")


def header(c: canvas.Canvas, kicker: str, title: str, sub: str | None = None) -> float:
    c.setFillColor(LIME)
    c.setFont("Segoe-Bold", 8.5)
    c.drawString(40, H - 40, kicker.upper())
    c.setFillColor(TEXT)
    c.setFont("Segoe-Bold", 27)
    c.drawString(40, H - 76, title)
    y = H - 88
    if sub:
        y = text(c, 40, H - 90, sub, size=10, color=MUTED, maxw=880, leading=14.5)
    return y


def crop(name: str, box: tuple[int, int, int, int] | None, src: str | None = None) -> tuple[Path, tuple[int, int]]:
    im = PILImage.open(SHOTS / (src or "x.png")).convert("RGB")
    if box is not None:
        im = im.crop(box)
    out = BUILD / f"{name}.png"
    im.save(out)
    return out, im.size


def picture(c: canvas.Canvas, path: Path, x: float, y_top: float, w: float, border: Color = STROKE2,
            radius: float = 9, bgfill: Color = PANEL) -> float:
    """Draw an image with rounded clipping + thin border. y_top based. Returns bottom y."""
    with PILImage.open(path) as im:
        iw, ih = im.size
    h = w * ih / iw
    y = y_top - h
    c.saveState()
    p = c.beginPath()
    p.roundRect(x, y, w, h, radius)
    c.clipPath(p, stroke=0, fill=0)
    c.drawImage(ImageReader(str(path)), x, y, width=w, height=h, mask="auto")
    c.restoreState()
    c.setStrokeColor(border)
    c.setLineWidth(0.9)
    c.roundRect(x, y, w, h, radius, stroke=1, fill=0)
    return y


def arrow(c: canvas.Canvas, x1: float, y1: float, x2: float, y2: float, color: Color = MUTED,
          lw: float = 1.1, dashed: bool = False) -> None:
    c.saveState()
    c.setStrokeColor(color)
    c.setFillColor(color)
    c.setLineWidth(lw)
    if dashed:
        c.setDash(3, 2.5)
    c.line(x1, y1, x2, y2)
    c.setDash()
    import math
    ang = math.atan2(y2 - y1, x2 - x1)
    size = 5.2
    p = c.beginPath()
    p.moveTo(x2, y2)
    p.lineTo(x2 - size * math.cos(ang - 0.42), y2 - size * math.sin(ang - 0.42))
    p.lineTo(x2 - size * math.cos(ang + 0.42), y2 - size * math.sin(ang + 0.42))
    p.close()
    c.drawPath(p, stroke=0, fill=1)
    c.restoreState()


# ================================================================== slides
def slide_01(c: canvas.Canvas) -> None:
    bg(c, 1)
    pill(c, 40, 476, "CONTEXTCON 2027  ·  THEME 2  ·  AGENTIC SUPPORT", LIME, LIME_BG, size=8, h=20, padx=10)
    c.setFillColor(TEXT)
    c.setFont("Segoe-Bold", 58)
    c.drawString(40, 388, "Solve")
    w = pdfmetrics.stringWidth("Solve", "Segoe-Bold", 58)
    c.setFillColor(LIME)
    c.drawString(40 + w, 388, "Once")
    c.setFillColor(TEXT)
    c.setFont("Segoe-Semi", 21)
    c.drawString(40, 350, "Never solve the same support ticket twice.")
    y = text(
        c, 40, 324,
        "A multi-agent support desk that remembers. Human-approved fixes become Meko shared memory, so the next "
        "agent — or the next customer with the same issue — reuses the verified resolution and skips diagnostics.",
        size=10.6, color=MUTED, maxw=420, leading=15.5,
    )
    # stat chips
    stats = [
        ("-80%", "tokens on repeat tickets", LIME),
        ("20 / 20", "repeats resolved from memory", CYAN),
        ("32 / 32", "resolved · same as baseline", LILAC),
    ]
    sx = 40
    for i, (big, small, col) in enumerate(stats):
        bw = 134
        card(c, sx, 96, bw, 82, PANEL, STROKE, r=10)
        c.setFillColor(col)
        c.setFont("Segoe-Bold", 19)
        c.drawString(sx + 12, 142, big)
        text(c, sx + 12, 132, small, size=8.2, color=MUTED, maxw=bw - 22, leading=11)
        sx += bw + 9
    c.setFillColor(DIM)
    c.setFont("Segoe", 8)
    c.drawString(40, 60, "Python · Streamlit · Meko MCP (Streamable HTTP) + Datapack REST API · 32-ticket reproducible benchmark")
    c.setFillColor(LILAC)
    c.setFont("Segoe-Semi", 8.5)
    c.drawString(40, 44, "github.com/vikrantzerozero7/solveonce")

    # hero screenshot
    path, _ = crop("hero_dashboard", (584, 60, 2880, 1700), "dashboard.png")
    card(c, 496, 130, 430, 326, HexColor("#0F0C22"), STROKE, r=14)
    picture(c, path, 502, 446, 418, STROKE2, radius=9)


def slide_02(c: canvas.Canvas) -> None:
    bg(c, 2)
    header(c, "The problem", "Every ticket starts from zero.",
           "Support teams re-solve the same issues thousands of times. The fix dies in the ticket thread, so the next "
           "customer — and the next agent — starts over.")
    cards = [
        ("01", "Full KB in every prompt", LILAC, PURPLE_BG,
         "A fresh agent has no memory of last week's fix. It stuffs every knowledge document into the prompt — "
         "about 8,300 tokens per ticket in our baseline — even for an issue solved yesterday."),
        ("02", "Same diagnostics, again", CYAN, CYAN_BG,
         "The agent runs the same checks for a different customer who describes the same problem in different words. "
         "The investigation is repeated step for step, ticket after ticket."),
        ("03", "The fix never becomes memory", PINK, PINK_BG,
         "What the agent learned stays in one conversation. Other agents cannot find it, cannot trust it and "
         "cannot reuse it. Onboarding a new agent starts from zero too."),
    ]
    x = 40
    for num, title, col, colbg, body in cards:
        card(c, x, 178, 286, 200, PANEL, STROKE, r=12)
        pill(c, x + 18, 360, num, col, colbg, size=9, h=20, padx=9)
        c.setFillColor(TEXT)
        c.setFont("Segoe-Bold", 14.5)
        c.drawString(x + 18, 322, title)
        text(c, x + 18, 302, body, size=9.6, color=MUTED, maxw=250, leading=14.6)
        x += 300
    card(c, 40, 82, 880, 78, HexColor("#13102A"), STROKE, r=10)
    c.setFillColor(LIME)
    c.setFont("Segoe-Bold", 21)
    c.drawString(58, 116, "7 steps  ·  ~8,300 tokens")
    c.setFillColor(MUTED)
    c.setFont("Segoe", 9.6)
    c.drawString(350, 118, "every baseline ticket in our benchmark — first occurrence or repeat alike.")
    c.setFillColor(DIM)
    c.setFont("Segoe", 8.4)
    c.drawString(58, 96, "The only thing that changes on a repeat ticket is the customer's name.")


def slide_03(c: canvas.Canvas) -> None:
    bg(c, 3)
    header(c, "The solution", "Separate solving from learning.",
           "Three agents and one human gate around Meko. Reuse is automatic when a verified learning exists; new "
           "learnings are written only after a reviewer approves them.")

    oy = 48  # shift the whole diagram down so it clears the subtitle

    def box(x, y_b, w, h, title, subtitle, accent, tsize=10, ssize=7.8, fill=PANEL):
        y = y_b - oy
        card(c, x, y, w, h, fill, accent, r=9, lw=1.1)
        c.setFillColor(TEXT)
        c.setFont("Segoe-Bold", tsize)
        c.drawString(x + 10, y + h - 17, title)
        if subtitle:
            text(c, x + 10, y + h - 24, subtitle, size=ssize, color=MUTED, maxw=w - 20, leading=10.3)

    def ay(y: float) -> float:
        return y - oy

    box(40, 330, 96, 50, "Ticket", "email · chat · web", STROKE2, tsize=10.5, ssize=7.5)
    box(166, 330, 120, 50, "Triage agent", "classify family", LILAC, tsize=10.5, ssize=7.6)
    box(318, 310, 158, 92, "Meko context_search", "shared memory · knowledge base · past conversations, searched "
        "before any work", LIME, tsize=11, ssize=7.8, fill=HexColor("#182012"))
    box(512, 386, 184, 56, "Warm path · repeat ticket", "reuse verified fix · skip diagnostics", LIME, tsize=10,
        ssize=7.7, fill=HexColor("#172010"))
    box(512, 290, 184, 72, "Cold path · first occurrence", "top KB chunks + 3 diagnostics + compose grounded reply",
        LILAC, tsize=10, ssize=7.8)
    box(512, 200, 184, 54, "Human approval gate", "approve → save to Meko · reject → escalate", AMBER, tsize=10,
        ssize=7.6, fill=HexColor("#241B0D"))
    box(736, 200, 184, 54, "Curator agent", "memory_add · conversation_add_message · track_token_usage", PURPLE,
        tsize=10, ssize=7.5, fill=HexColor("#1B1640"))
    box(736, 310, 184, 66, "Meko shared memory", "[SOLUTION][family:<key>] verified fix + metadata", LIME,
        tsize=10, ssize=7.7, fill=HexColor("#172010"))
    box(736, 398, 184, 44, "Customer reply + trace", "answer, sources, steps, tokens", CYAN, tsize=10, ssize=7.5,
        fill=HexColor("#101E2A"))

    # arrows
    arrow(c, 136, ay(355), 164, ay(355), MUTED)
    arrow(c, 286, ay(355), 316, ay(355), MUTED)
    # search -> warm / cold
    arrow(c, 476, ay(381), 510, ay(408), LIME)
    arrow(c, 476, ay(344), 510, ay(334), LILAC)
    arrow(c, 696, ay(414), 734, ay(414), LIME)
    arrow(c, 604, ay(290), 604, ay(256), AMBER)
    arrow(c, 604, ay(200), 734, ay(228), AMBER)
    arrow(c, 828, ay(256), 828, ay(308), PURPLE)
    arrow(c, 828, ay(376), 828, ay(396), LIME, dashed=True)

    # labels
    c.setFillColor(LIME_DIM)
    c.setFont("Segoe-Bold", 7.2)
    c.drawString(472, ay(448), "verified hit")
    c.setFillColor(LILAC)
    c.setFont("Segoe-Bold", 6.8)
    c.drawString(479, 300, "no memory")
    c.setFillColor(AMBER)
    c.setFont("Segoe-Bold", 7.2)
    c.drawString(612, ay(266), "approve")
    c.setFillColor(LIME_DIM)
    c.drawString(736, ay(274), "↑ reused by future searches")
    c.setFillColor(PURPLE)
    c.setFont("Segoe-Bold", 7.2)
    c.drawString(839, ay(282), "memory_add")

    # bottom strip
    notes = [
        ("Search first", "Every ticket calls Meko context_search before any work."),
        ("Human approved", "New learnings are saved only after a reviewer approves them."),
        ("Reuse is automatic", "A verified memory hit skips diagnostics, KB stuffing and approval."),
    ]
    x = 40
    for title, body in notes:
        card(c, x, 62, 286, 70, HexColor("#13102A"), STROKE, r=10)
        c.setFillColor(TEXT)
        c.setFont("Segoe-Bold", 9.8)
        c.drawString(x + 14, 110, title)
        text(c, x + 14, 99, body, size=8.3, color=MUTED, maxw=258, leading=11.5)
        x += 300


def slide_04(c: canvas.Canvas) -> None:
    bg(c, 4)
    header(c, "Use of Meko — 30% of judging", "Meko is the context layer, not an add-on.",
           "Every ticket lifecycle step goes through Meko: search → approve → memory write → conversation trace → "
           "token accounting → knowledge ingestion.")

    # left: MCP table
    lx, lw_ = 40, 430
    card(c, lx, 196, lw_, 190, PANEL, STROKE, r=12)
    pill(c, lx + 16, 374, "MCP · STREAMABLE HTTP", CYAN, CYAN_BG, size=7.8, h=18, padx=8)
    c.setFillColor(DIM)
    c.setFont("Segoe-Bold", 7.6)
    c.drawString(lx + 16, 347, "TOOL")
    c.drawString(lx + 170, 347, "HOW SOLVEONCE USES IT")
    rows = [
        ("context_search", "Called on every ticket before solving; memories, KB and conversations in one call."),
        ("memory_add", "Curator writes approved [SOLUTION][family:<key>] learnings with metadata."),
        ("conversation_create + add_message", "One conversation per ticket; reply, reasoning, plan, approval."),
        ("track_token_usage", "Tokens recorded against each ticket's Meko conversation."),
        ("memory_get_all", "Memory & Learnings page lists and promotes learnings."),
    ]
    y = 338
    for tool, desc in rows:
        c.setFillColor(CYAN)
        c.setFont("Mono", 7.7)
        c.drawString(lx + 16, y - 9, tool)
        y2 = text(c, lx + 170, y, desc, size=8.3, color=MUTED, maxw=lw_ - 184, leading=10.6)
        y = min(y - 28, y2 - 5)
    # right: REST table
    rx, rw = 490, 430
    card(c, rx, 196, rw, 190, PANEL, STROKE, r=12)
    pill(c, rx + 16, 374, "DATAPACK REST API", LILAC, PURPLE_BG, size=7.8, h=18, padx=8)
    c.setFillColor(DIM)
    c.setFont("Segoe-Bold", 7.6)
    c.drawString(rx + 16, 347, "ENDPOINT")
    c.drawString(rx + 206, 347, "HOW SOLVEONCE USES IT")
    rows2 = [
        ("GET / POST /datapacks", "Finds or creates the SolveOnce datapack on first use."),
        ("…/knowledge-bases/upload-url", "Uploads the 7 NimbusDesk docs (S3 multipart + status polling)."),
        ("GET …/knowledge-bases/documents", "Knowledge Base page: indexed documents and chunks."),
        ("POST /promote-memories", "Promotes a learning to collective memory from the Memory page."),
        ("…/artifacts", "Optional digest storage; put/get round-trip covered by tests."),
    ]
    y = 338
    for tool, desc in rows2:
        c.setFillColor(LILAC)
        c.setFont("Mono", 7.2)
        c.drawString(rx + 16, y - 9, tool)
        y2 = text(c, rx + 206, y, desc, size=8.3, color=MUTED, maxw=rw - 220, leading=10.6)
        y = min(y - 28, y2 - 5)

    # bottom: mode cards
    card(c, 40, 62, 430, 118, HexColor("#172010"), HexColor("#3A4A1E"), r=12)
    pill(c, 56, 164, "LIVE MODE · MEKO_API_KEY SET", LIME, LIME_BG, size=7.4, h=17)
    text(c, 56, 140,
         "The app talks to Meko Cloud. Sidebar shows “Meko Cloud”. Knowledge is seeded with scripts/seed.py; memory, "
         "conversations and token traces live in your datapack. Failures surface as explicit errors.",
         size=8.6, color=HexColor("#D8E6B8"), maxw=398, leading=12)

    card(c, 490, 62, 430, 118, HexColor("#241B0D"), HexColor("#4A3818"), r=12)
    pill(c, 506, 164, "DEV / BENCHMARK · NO KEY", AMBER, AMBER_BG, size=7.4, h=17)
    text(c, 506, 140,
         "A bundled Meko-compatible mirror (SQLite) implements the same primitives offline, so tests, screenshots and "
         "the benchmark are reproducible without spending quota. The sidebar always says “Local mirror · dev mode” — "
         "the UI never pretends it is Meko Cloud.",
         size=8.6, color=HexColor("#EAD9B8"), maxw=398, leading=12)


def _solve_crop(name: str, src: str) -> Path:
    # Crop away the Streamlit sidebar (ends at x≈580 px at 2x) and keep the result + reply area.
    path, _ = crop(name, (584, 36, 2880, 1540), src)
    return path


def slide_05(c: canvas.Canvas) -> None:
    bg(c, 5)
    header(c, "Live demo · 1 · first occurrence", "Cold ticket: diagnose, then pause for a human.",
           "TCK-1001 · Northstar Freight · “Users stuck in a login loop after SSO redirect” · high priority.")
    img = _solve_crop("cold_pending", "solve_cold_pending.png")
    picture(c, img, 36, 416, 566, STROKE2, radius=10)
    x = 620
    c.setFillColor(LIME)
    c.setFont("Segoe-Bold", 8)
    c.drawString(x, 408, "WHAT HAPPENS")
    items = [
        ("Triage", "Classifies SSO / SAML login loop as Authentication · high priority (confidence 0.83).", LILAC),
        ("context_search", "Meko returns 4 relevant KB chunks, 0 memories, 0 conversations.", CYAN),
        ("Diagnostics", "3 checks run: SSO settings, IdP metadata, recent login events.", AMBER),
        ("Grounded reply", "Fix composed from retrieved NimbusDesk docs and verified against markers.", GREEN),
    ]
    y = 390
    for title, body, col in items:
        c.setFillColor(col)
        c.circle(x + 4, y - 5, 2.6, stroke=0, fill=1)
        c.setFillColor(TEXT)
        c.setFont("Segoe-Bold", 9.8)
        c.drawString(x + 16, y - 9, title)
        y = text(c, x + 16, y - 14, body, size=8.4, color=MUTED, maxw=284, leading=11.4) - 6

    card(c, x, 86, 302, 104, PANEL, AMBER, r=11, lw=1.1)
    pill(c, x + 14, 176, "AWAITING HUMAN APPROVAL", AMBER, AMBER_BG, size=7.4, h=17)
    c.setFillColor(TEXT)
    c.setFont("Segoe-Bold", 18)
    c.drawString(x + 14, 136, "8 steps · 2,691 tokens")
    text(c, x + 14, 122,
         "≈21 ms orchestration on the local mirror. Nothing has been written to shared memory yet — the fix is "
         "proposed, not learned.", size=8.4, color=MUTED, maxw=274, leading=11.5)


def slide_06(c: canvas.Canvas) -> None:
    bg(c, 6)
    header(c, "Live demo · 2 · human-in-the-loop", "Approve → the curator writes the learning.",
           "Human approval is the gate between solving and learning. Rejecting escalates the ticket and stores nothing.")
    img = _solve_crop("cold_saved", "solve_cold.png")
    picture(c, img, 36, 416, 540, STROKE2, radius=10)
    x = 594
    c.setFillColor(LIME)
    c.setFont("Segoe-Bold", 8)
    c.drawString(x, 408, "MEMORY WRITTEN AFTER APPROVAL")
    card(c, x, 262, 326, 130, HexColor("#12170D"), HexColor("#3A4A1E"), r=11)
    mem = (
        "[SOLUTION][family:sso_login_loop] Verified fix for sso / saml login loop. Symptoms: identity provider "
        "users bounce between IdP and NimbusDesk sign-in, SAML assertion expired, login loop after redirect. "
        "Resolution: Enable the 5-minute SSO clock skew tolerance in Admin → Security → Single Sign-On, re-sync IdP "
        "metadata, and verify the ACS URL https://app.nimbusdesk.example/sso/saml/acs. Ask the user to retry in a "
        "private window. (Verified on ticket TCK-1001; approved by Priya (support lead); human-in-the-loop.)"
    )
    text(c, x + 14, 380, mem, font="Mono", size=7.1, color=HexColor("#D9F99D"), maxw=298, leading=9.8)

    items = [
        ("memory_add", "Stores the tagged learning with family, ticket, markers and approver metadata.", LIME),
        ("conversation_add_message", "Saves the reply, reasoning and plan in the ticket's Meko conversation.", CYAN),
        ("track_token_usage", "Records 2,691 tokens against that conversation.", LILAC),
    ]
    y = 246
    for title, body, col in items:
        c.setFillColor(col)
        c.circle(x + 4, y - 5, 2.6, stroke=0, fill=1)
        c.setFillColor(TEXT)
        c.setFont("Mono", 8.4)
        c.drawString(x + 15, y - 8, title)
        y = text(c, x + 15, y - 13, body, size=8.2, color=MUTED, maxw=302, leading=11.0) - 5

    card(c, x, 52, 326, 64, HexColor("#13102A"), STROKE, r=10)
    c.setFillColor(LIME)
    c.setFont("Segoe-Bold", 16)
    c.drawString(x + 14, 90, "11 steps  ·  2,691 tokens")
    c.setFillColor(MUTED)
    c.setFont("Segoe", 8.0)
    c.drawString(x + 14, 72, "first-time investment · approved by Priya (support lead)")
    c.setFillColor(DIM)
    c.setFont("Segoe", 7.6)
    c.drawString(x + 14, 60, "4 extra steps persist the learning, trace and token usage")


def slide_07(c: canvas.Canvas) -> None:
    bg(c, 7)
    header(c, "Live demo · 3 · repeat ticket", "Different customer. Same family. Zero diagnostics.",
           "TCK-1013 · Helio Energy · “SAML assertion expired when staff open NimbusDesk” — a paraphrased repeat of TCK-1001.")
    img = _solve_crop("warm", "solve_warm.png")
    picture(c, img, 36, 416, 500, STROKE2, radius=10)

    x = 582
    pill(c, x, 412, "LIVE PAIR · TCK-1001 → TCK-1013", LIME, LIME_BG, size=7.6, h=18, padx=8)
    rows = [
        ("Agent steps", "11", "6"),
        ("Tokens", "2,691", "1,685"),
        ("Diagnostics", "3", "0"),
        ("KB chunks in reply", "4", "0"),
        ("Human approvals", "1", "0"),
    ]
    card(c, x, 224, 338, 170, PANEL, STROKE, r=11)
    c.setFillColor(DIM)
    c.setFont("Segoe-Bold", 7.3)
    c.drawString(x + 16, 378, "METRIC")
    c.drawRightString(x + 228, 378, "COLD")
    c.drawRightString(x + 322, 378, "REPEAT")
    y = 370
    for label, cold, rep in rows:
        c.setStrokeColor(HexColor("#241E48"))
        c.setLineWidth(0.6)
        c.line(x + 14, y, x + 324, y)
        c.setFillColor(MUTED)
        c.setFont("Segoe", 9.3)
        c.drawString(x + 16, y - 19, label)
        c.setFillColor(TEXT)
        c.setFont("Segoe-Semi", 9.8)
        c.drawRightString(x + 228, y - 19, cold)
        c.setFillColor(LIME)
        c.setFont("Segoe-Bold", 10.5)
        c.drawRightString(x + 322, y - 19, rep)
        y -= 29

    card(c, x, 92, 338, 120, HexColor("#172010"), HexColor("#3A4A1E"), r=11)
    text(c, x + 16, 196,
         "Meko returned the learning written for Northstar Freight's ticket on Helio Energy's paraphrased ticket. "
         "Because it carries a verified [SOLUTION][family:sso_login_loop] tag, the resolver reuses it and checks the "
         "reply against the fix markers — no new approval needed. Across the benchmark, repeats average 44% fewer "
         "tokens and 46% fewer steps than first-time tickets.",
         size=8.5, color=HexColor("#D8E6B8"), maxw=306, leading=11.8)


def slide_08(c: canvas.Canvas) -> None:
    bg(c, 8)
    data = json.loads((ROOT / "results" / "eval_results.json").read_text(encoding="utf-8"))
    s = data["summary"]
    header(c, "Benchmark · reproducible locally in ~2 seconds", "-80% tokens on repeat tickets, at the same 32/32 quality.",
           "32 synthetic tickets (12 first occurrences + 20 paraphrased repeats, 12 issue families) · identical scoring in both modes.")

    # ----- left: grouped bar chart
    cx0, cy0 = 86, 112
    cw, ch = 390, 246
    vmax = 9000
    c.setFillColor(DIM)
    c.setFont("Segoe-Bold", 7.5)
    c.drawString(40, 392, "AVG TOKENS PER TICKET  ·  LOWER IS BETTER")
    for tick in [0, 2000, 4000, 6000, 8000]:
        yy = cy0 + ch * tick / vmax
        c.setStrokeColor(HexColor("#241E48"))
        c.setLineWidth(0.6)
        c.line(cx0, yy, cx0 + cw, yy)
        c.setFillColor(DIM)
        c.setFont("Segoe", 7.5)
        c.drawRightString(cx0 - 8, yy - 2.5, f"{tick:,}")
    groups = [
        ("All 32", s["baseline"]["overall"]["tokens_total"]["mean"], s["meko"]["overall"]["tokens_total"]["mean"]),
        ("First-time 12", s["baseline"]["first"]["tokens_total"]["mean"], s["meko"]["first"]["tokens_total"]["mean"]),
        ("Repeat 20", s["baseline"]["repeat"]["tokens_total"]["mean"], s["meko"]["repeat"]["tokens_total"]["mean"]),
    ]
    gw = cw / 3
    for i, (label, base, meko) in enumerate(groups):
        gx = cx0 + gw * i + gw / 2
        for j, (val, col, txtcol, name) in enumerate([(base, PURPLE_BAR, MUTED, "Baseline"), (meko, LIME, LIME, "SolveOnce + Meko")]):
            bw = 34
            bx = gx - bw - 3 + j * (bw + 6)
            bh = ch * val / vmax
            c.setFillColor(col)
            c.roundRect(bx, cy0, bw, bh, 3, stroke=0, fill=1)
            c.setFillColor(txtcol)
            c.setFont("Segoe-Bold", 8.6)
            c.drawCentredString(bx + bw / 2, cy0 + bh + 5, f"{val:,.0f}")
        c.setFillColor(MUTED)
        c.setFont("Segoe-Semi", 8.6)
        c.drawCentredString(gx, cy0 - 17, label)
        if i == 2:
            c.setFillColor(LIME)
            c.setFont("Segoe-Bold", 8.6)
            c.drawCentredString(gx, cy0 - 29, "-80.0% tokens")
        elif i == 0:
            c.setFillColor(LILAC)
            c.setFont("Segoe-Bold", 8.6)
            c.drawCentredString(gx, cy0 - 29, "-74.0% tokens")
    # legend
    c.setFillColor(PURPLE_BAR)
    c.roundRect(86, 56, 9, 9, 2, stroke=0, fill=1)
    c.setFillColor(MUTED)
    c.setFont("Segoe", 8.2)
    c.drawString(100, 58, "Baseline: no shared memory, full KB stuffed in every prompt")
    c.setFillColor(LIME)
    c.roundRect(86, 42, 9, 9, 2, stroke=0, fill=1)
    c.setFillColor(MUTED)
    c.drawString(100, 44, "SolveOnce + Meko: context_search, reuse verified memory, curate learnings")

    # ----- right: table
    tx, tw = 520, 400
    c.setFillColor(DIM)
    c.setFont("Segoe-Bold", 7.5)
    c.drawString(tx, 392, "WHAT CHANGED")
    right = tx + tw
    c.setFillColor(DIM)
    c.setFont("Segoe-Bold", 7.3)
    c.drawRightString(tx + 190, 378, "BASELINE")
    c.drawRightString(tx + 290, 378, "SOLVEONCE")
    c.drawRightString(right, 378, "CHANGE")
    rows = [
        ("Tickets resolved", "32 / 32", "32 / 32", "same", MUTED),
        ("Avg tokens — all 32", "8,339", "2,169", "-74.0%", LIME),
        ("Avg tokens — first-time 12", "8,342", "3,000", "-64.0%", LIME),
        ("Avg tokens — repeat 20", "8,338", "1,670", "-80.0%", LIME),
        ("Avg steps — repeat 20", "7.0", "6.0", "-14.3%", LIME),
        ("Repeats reused from memory", "0 / 20", "20 / 20", "all", CYAN),
        ("Learnings saved (approved)", "0", "12", "1 / family", LILAC),
        ("Total tokens, 32 tickets", "266,861", "69,393", "-74.0%", LIME),
    ]
    y = 370
    row_h = 25.2
    for label, base, meko, delta, dcol in rows:
        c.setStrokeColor(HexColor("#241E48"))
        c.setLineWidth(0.6)
        c.line(tx, y, right, y)
        c.setFillColor(TEXT)
        c.setFont("Segoe", 8.7)
        c.drawString(tx, y - 17, label)
        c.setFillColor(MUTED)
        c.setFont("Segoe", 8.7)
        c.drawRightString(tx + 190, y - 17, base)
        c.setFillColor(TEXT)
        c.setFont("Segoe-Semi", 8.7)
        c.drawRightString(tx + 290, y - 17, meko)
        c.setFillColor(dcol)
        c.setFont("Segoe-Bold", 8.5)
        c.drawRightString(right, y - 17, delta)
        y -= row_h
    c.setStrokeColor(HexColor("#241E48"))
    c.line(tx, y, right, y)

    card(c, 520, 54, 400, 98, PANEL, STROKE, r=10)
    text(c, 534, 142,
         "Repeat vs first-time inside SolveOnce: -44.4% tokens and -45.5% steps. First-time tickets spend 11 steps vs 7 "
         "(persisting the learning, trace and usage); every repeat then pays it back. Tokens = transparent estimator "
         "ceil(chars/4), deterministic engine, local mirror.", size=8.0, color=MUTED, maxw=374, leading=11)


def slide_09(c: canvas.Canvas) -> None:
    bg(c, 9)
    header(c, "Observability", "Every learning is inspectable. Every step is traced.",
           "Memory & Learnings shows what Meko knows and who approved it. Trace Explorer replays each ticket step by step with tool calls, sources and token counts.")
    mem = crop("mem_crop", (584, 60, 2880, 690), "memory.png")[0]
    steps = crop("trace_crop", (584, 740, 2880, 2190), "trace_steps.png")[0]

    # left: trace explorer steps (the hero)
    c.setFillColor(CYAN)
    c.setFont("Segoe-Bold", 8)
    c.drawString(40, 392, "TRACE EXPLORER  ·  WARM TICKET TCK-1013  ·  6 STEPS, ZERO DIAGNOSTICS")
    picture(c, steps, 40, 382, 520, STROKE2, radius=9)

    # right: memory page + notes
    x = 586
    c.setFillColor(LIME)
    c.setFont("Segoe-Bold", 8)
    c.drawString(x, 392, "MEMORY & LEARNINGS  ·  WHAT MEKO NOW KNOWS")
    picture(c, mem, x, 382, 334, STROKE2, radius=9)

    blocks = [
        ("Structured, tagged learnings", LIME,
         "[SOLUTION][family:<key>] with symptoms, resolution, ticket id, fix markers and approver. Self-describing, "
         "searchable across agents and customers."),
        ("Human-in-the-loop by default", AMBER,
         "Cold tickets pause at awaiting_approval. Approve writes memory_add; reject escalates and stores nothing. "
         "The approval is a recorded trace step."),
        ("Traceable agent pipeline", CYAN,
         "Each step records the agent, tool, prompt, output, sources, tokens and duration. The warm trace shows the "
         "skipped diagnostics explicitly."),
        ("Meko conversation + token accounting", LILAC,
         "One Meko conversation per ticket stores reply, reasoning and plan; track_token_usage ties the ticket's "
         "tokens to it."),
    ]
    y = 270
    for title, col, body in blocks:
        c.setFillColor(col)
        c.circle(x + 4, y - 6, 2.8, stroke=0, fill=1)
        c.setFillColor(TEXT)
        c.setFont("Segoe-Bold", 10.2)
        c.drawString(x + 15, y - 9, title)
        y = text(c, x + 15, y - 15, body, size=8.3, color=MUTED, maxw=320, leading=11.2) - 9
    c.setFillColor(DIM)
    c.setFont("Segoe", 7.2)
    c.drawString(x, 62, "Local mirror (dev mode): one approved learning (TCK-1001) reused by TCK-1013.")


def slide_10(c: canvas.Canvas) -> None:
    bg(c, 10)
    header(c, "Why it matters", "Solve once. Remember forever.",
           "SolveOnce turns every resolved ticket into reusable organizational memory — with a human deciding what gets remembered.")
    # left: impact
    card(c, 40, 150, 430, 228, PANEL, STROKE, r=12)
    c.setFillColor(LIME)
    c.setFont("Segoe-Bold", 8)
    c.drawString(58, 360, "WHAT CHANGES FOR A SUPPORT TEAM")
    bullets = [
        ("6,668 tokens saved per repeat ticket", "vs the baseline's ~8,300 — and 44% fewer tokens, 46% fewer steps than SolveOnce's own first-time tickets."),
        ("One approval serves every future ticket", "A learning written once is reused across customers, agents and channels by issue family."),
        ("Consistent, verified answers", "Replies are composed from approved learnings and checked against required fix markers."),
        ("Memory that outlives the agent", "New agents inherit the team's verified playbook on day one — nothing stays trapped in a thread."),
    ]
    y = 342
    for title, body in bullets:
        c.setFillColor(LIME)
        c.circle(62, y - 5, 2.4, stroke=0, fill=1)
        c.setFillColor(TEXT)
        c.setFont("Segoe-Bold", 9.6)
        c.drawString(74, y - 9, title)
        y = text(c, 74, y - 14, body, size=8.2, color=MUTED, maxw=380, leading=11.2) - 7

    # right: honest notes
    card(c, 490, 150, 430, 228, PANEL, STROKE, r=12)
    c.setFillColor(AMBER)
    c.setFont("Segoe-Bold", 8)
    c.drawString(508, 360, "HONEST NOTES & WHAT’S NEXT")
    notes = [
        "NimbusDesk, its tickets and diagnostics are synthetic but realistic; the diagnostic loop is isolated so real admin/ticketing APIs can replace it.",
        "Triage is a transparent keyword-weight classifier (32/32 on the synthetic set); an optional OpenAI-compatible LLM polishes replies without dropping fix markers.",
        "Benchmark tokens use a transparent estimator (ceil(chars/4)) and run on the local Meko-compatible mirror; the live app uses Meko Cloud whenever MEKO_API_KEY is set.",
        "Next: real tool integrations, embedding triage for open-ended tickets, automatic promotion of frequently reused learnings to collective memory.",
    ]
    y = 342
    for note in notes:
        c.setFillColor(AMBER)
        c.circle(512, y - 5, 2.1, stroke=0, fill=1)
        y = text(c, 523, y, note, size=8.2, color=MUTED, maxw=384, leading=11.2) - 7

    # bottom: run + links
    card(c, 40, 62, 880, 72, HexColor("#13102A"), STROKE, r=11)
    c.setFillColor(TEXT)
    c.setFont("Segoe-Bold", 9.4)
    c.drawString(56, 114, "Run it yourself (≈2 minutes)")
    c.setFillColor(LIME)
    c.setFont("Mono", 8.4)
    c.drawString(56, 98, "pip install -r requirements.txt  ·  streamlit run app.py  ·  python scripts/run_eval.py")
    c.setFillColor(MUTED)
    c.setFont("Segoe", 8.2)
    c.drawString(56, 79, "python -m unittest discover -s tests -v   →   9 tests · benchmark writes results/eval_report.md and .csv")
    c.setFillColor(LILAC)
    c.setFont("Segoe-Semi", 8.6)
    c.drawRightString(904, 114, "github.com/vikrantzerozero7/solveonce")
    c.setFillColor(DIM)
    c.setFont("Segoe", 8.0)
    c.drawRightString(904, 98, "README · docs/ARCHITECTURE.md · docs/METRICS.md")
    c.drawRightString(904, 79, "Demo video · live app · this deck")


SLIDES = [slide_01, slide_02, slide_03, slide_04, slide_05, slide_06, slide_07, slide_08, slide_09, slide_10]


def main() -> None:
    c = canvas.Canvas(str(OUT), pagesize=(W, H))
    c.setTitle("SolveOnce — Never solve the same ticket twice")
    c.setAuthor("SolveOnce · ContextCon 2027 Theme 2")
    c.setSubject("Agentic support on Meko shared memory")
    for fn in SLIDES:
        fn(c)
        c.showPage()
    c.save()
    print(f"wrote {OUT} ({OUT.stat().st_size / 1024:.0f} KB, {len(SLIDES)} slides)")


if __name__ == "__main__":
    main()
