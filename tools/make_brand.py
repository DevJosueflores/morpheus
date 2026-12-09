"""Generate Morpheus brand assets (requires Pillow; core has zero deps).

Original mascot: a cute rounded little monster chief with a colorful
face as the focal point. The logo is the face only, on a transparent
background: no square, frame, wordmark or black background. The
animated logo adds moving antennae/nodes and a living face (eyes look
around and blink; cheeks, mouth, star and ears move subtly), all
drawn frame by frame by this script — it is code, not a video.
Not based on any existing character.
Outputs: docs/morpheus-face.gif (animated logo), docs/banner.gif
(animated), docs/architecture-loop.gif (animated face in the center),
plus docs/avatar.png and docs/social-preview.png — the only static
faces, kept solely because profile/social platforms require static
images; they are never displayed in the README/docs.
"""

import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

DOCS = Path(__file__).resolve().parents[1] / "docs"
FONT_DIR = "/usr/share/fonts/truetype/dejavu"
BLACK, WHITE = (10, 10, 10), (255, 255, 255)
FACE = (43, 29, 22)         # dark brown/black face base
EYE = (255, 255, 255)
HORN = (124, 92, 255)       # violet horns
CHEEK = (255, 158, 158)     # coral cheeks
ORB = (255, 209, 102)       # agent orbs


def font(name, size):
    return ImageFont.truetype(f"{FONT_DIR}/{name}", size)


def mascot(draw, cx, cy, r, network=True):
    """Draw the Morpheus mascot centered at (cx, cy), face radius r.

    network=False draws the face logo only (horns and facial features),
    with no orbiting orbs or connecting lines.
    """
    # Orbiting agent orbs (the community he coordinates).
    for i in range(6 if network else 0):
        a = math.radians(i * 60 - 90)
        ox, oy = cx + 1.55 * r * math.cos(a), cy + 1.55 * r * math.sin(a)
        draw.line([cx, cy, ox, oy], fill=(90, 90, 90), width=max(2, r // 28))
        draw.ellipse([ox - r * .13, oy - r * .13, ox + r * .13, oy + r * .13],
                     fill=ORB, outline=BLACK, width=max(2, r // 30))
    # Horns.
    for sign in (-1, 1):
        draw.polygon([(cx + sign * .62 * r, cy - .72 * r),
                      (cx + sign * .95 * r, cy - 1.45 * r),
                      (cx + sign * .18 * r, cy - .95 * r)],
                     fill=HORN, outline=BLACK)
    # Colorful rounded face — the focal point.
    draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=FACE,
                 outline=WHITE, width=max(3, r // 22))
    # Cheeks.
    for sign in (-1, 1):
        x = cx + sign * .58 * r
        draw.ellipse([x - .2 * r, cy + .18 * r, x + .2 * r, cy + .52 * r],
                     fill=CHEEK)
    # Big friendly eyes.
    for sign in (-1, 1):
        x = cx + sign * .36 * r
        draw.ellipse([x - .17 * r, cy - .34 * r, x + .17 * r, cy + .06 * r],
                     fill=EYE)
        draw.ellipse([x - .08 * r, cy - .24 * r, x + .08 * r, cy - .04 * r],
                     fill=(20, 160, 140))
        draw.ellipse([x - .035 * r, cy - .19 * r, x + .035 * r, cy - .09 * r],
                     fill=BLACK)
    # Smile.
    draw.arc([cx - .34 * r, cy + .02 * r, cx + .34 * r, cy + .62 * r],
             start=15, end=165, fill=(143, 227, 208), width=max(3, r // 18))
    # Chief star on the forehead.
    sx, sy, sr = cx, cy - .62 * r, .16 * r
    pts = []
    for i in range(10):
        a = math.radians(i * 36 - 90)
        rad = sr if i % 2 == 0 else sr * .45
        pts.append((sx + rad * math.cos(a), sy + rad * math.sin(a)))
    draw.polygon(pts, fill=ORB, outline=BLACK)


def logo(size=1024):
    """Face-only logo on transparency: no square, frame or text."""
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    mascot(d, size // 2, int(size * .56), int(size * .34), network=False)
    return img


def _blink(t):
    """1 = eyes open, ~0 = closed; two quick blinks per loop."""
    factor = 1.0
    for center in (0.46, 0.90):
        distance = abs(t - center)
        if distance < 0.035:
            factor = min(factor, max(0.06, distance / 0.035))
    return factor


def animated_face_frame(t, size=720):
    """One transparent frame of the living Morpheus face logo.

    t is the loop phase in [0, 1). Antennae and the nodes around him
    sway/orbit, the eyes look around and blink, and the cheeks, mouth,
    forehead star and ears/horns move subtly. No square, frame, text
    or background is drawn.
    """
    scale = 2  # supersample, then downscale for smooth edges
    img = Image.new("RGBA", (size * scale, size * scale), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    u = size * scale / 720.0
    phase = 2 * math.pi * t
    cx = 360 * u
    cy = (392 + 7 * math.sin(phase)) * u
    r = 218 * u
    squash = 1 + 0.012 * math.sin(2 * phase)

    # Small agent nodes orbiting around him (no connecting frame).
    node_colors = [ORB, (143, 227, 208), HORN, CHEEK, (20, 160, 140), ORB]
    for i, color in enumerate(node_colors):
        angle = phase * 0.55 + i * math.pi / 3 - math.pi / 2
        nx = cx + 302 * u * math.cos(angle)
        ny = cy - 18 * u + 282 * u * math.sin(angle)
        nr = (10 + 3.5 * math.sin(phase * 2 + i * 1.7)) * u
        d.ellipse([nx - nr, ny - nr, nx + nr, ny + nr], fill=color,
                  outline=BLACK, width=max(2, int(3 * u)))

    # Antennae rising between the ears, tips swaying with gold nodes.
    for sign in (-1, 1):
        sway = 20 * math.sin(phase + sign * 0.9)
        base = (cx + sign * 0.30 * r, cy - 0.92 * r)
        tip = (cx + sign * 0.52 * r + sway * u,
               cy - 1.48 * r + 9 * u * math.cos(phase + sign))
        mid = ((base[0] + tip[0]) / 2 + sign * 16 * u,
               (base[1] + tip[1]) / 2)
        d.line([base, mid, tip], fill=(20, 160, 140), width=int(9 * u),
               joint="curve")
        nr = (17 + 3 * math.sin(2 * phase + sign)) * u
        d.ellipse([tip[0] - nr, tip[1] - nr, tip[0] + nr, tip[1] + nr],
                  fill=ORB, outline=BLACK, width=max(2, int(3 * u)))

    # Ears/horns wiggle gently, each on its own phase.
    for sign in (-1, 1):
        wiggle = 13 * u * math.sin(phase + sign * 1.3)
        d.polygon([(cx + sign * .62 * r, cy - .72 * r),
                   (cx + sign * .98 * r + wiggle, cy - 1.42 * r),
                   (cx + sign * .16 * r, cy - .94 * r)],
                  fill=HORN, outline=BLACK)

    # Dark-brown round face.
    d.ellipse([cx - r, cy - r * squash, cx + r, cy + r * squash],
              fill=FACE, outline=WHITE, width=max(3, int(9 * u)))

    # Cheeks pulse softly.
    cheek_r = (0.20 + 0.018 * math.sin(2 * phase + 0.6)) * r
    for sign in (-1, 1):
        x = cx + sign * .58 * r
        y = cy + .35 * r + 3 * u * math.sin(phase)
        d.ellipse([x - cheek_r, y - cheek_r * .82,
                   x + cheek_r, y + cheek_r * .82], fill=CHEEK)

    # Eyes look left, up, right and down around the loop, and blink.
    look_x = 0.075 * r * math.sin(phase)
    look_y = 0.045 * r * math.sin(2 * phase + 0.7)
    open_factor = _blink(t)
    for sign in (-1, 1):
        x = cx + sign * .36 * r
        eye_h = .20 * r * open_factor
        if open_factor > 0.18:
            d.ellipse([x - .17 * r, cy - .14 * r - eye_h,
                       x + .17 * r, cy - .14 * r + eye_h], fill=EYE)
            px, py = x + look_x, cy - .14 * r + look_y * open_factor
            d.ellipse([px - .082 * r, py - .10 * r * open_factor,
                       px + .082 * r, py + .10 * r * open_factor],
                      fill=(20, 160, 140))
            d.ellipse([px - .036 * r, py - .05 * r * open_factor,
                       px + .036 * r, py + .05 * r * open_factor],
                      fill=BLACK)
            d.ellipse([px + .018 * r, py - .055 * r * open_factor,
                       px + .052 * r, py - .02 * r * open_factor],
                      fill=WHITE)
        else:  # closed eyelid
            d.arc([x - .16 * r, cy - .22 * r, x + .16 * r, cy - .02 * r],
                  start=15, end=165, fill=(143, 227, 208),
                  width=max(3, int(8 * u)))

    # Mouth: the smile widens and deepens a little as he breathes.
    smile = 0.5 + 0.5 * math.sin(phase + 0.4)
    mw = (.30 + .045 * smile) * r
    d.arc([cx - mw, cy + .02 * r, cx + mw,
           cy + (.52 + .10 * smile) * r],
          start=18, end=162, fill=(143, 227, 208),
          width=max(3, int(11 * u)))

    # Forehead star twinkles: slow rotation plus a gentle pulse.
    sx, sy = cx, cy - .63 * r + 3 * u * math.sin(2 * phase)
    sr = (.15 + .022 * math.sin(3 * phase)) * r
    pts = []
    for i in range(10):
        a = math.radians(i * 36 - 90) + 0.22 * math.sin(phase)
        rad = sr if i % 2 == 0 else sr * .45
        pts.append((sx + rad * math.cos(a), sy + rad * math.sin(a)))
    d.polygon(pts, fill=ORB, outline=BLACK)

    return img.resize((size, size), Image.LANCZOS)


def save_animated_face(path, frames=44, duration=75, size=640):
    """Save the transparent animated face GIF (code-drawn frames)."""
    images = []
    for i in range(frames):
        frame = animated_face_frame(i / frames, size=size)
        # Threshold alpha so GIF transparency stays clean (no halo).
        alpha = frame.getchannel("A").point(lambda a: 255 if a > 96 else 0)
        frame.putalpha(alpha)
        quantized = frame.convert("RGB").quantize(
            colors=96, method=Image.MEDIANCUT)
        # Reserve palette index 255 for transparency.
        mask = Image.eval(alpha, lambda a: 255 if a == 0 else 0)
        quantized.paste(255, mask=mask)
        quantized.info["transparency"] = 255
        images.append(quantized)
    images[0].save(path, save_all=True, append_images=images[1:],
                   duration=duration, loop=0, transparency=255,
                   disposal=2, optimize=True)


def banner(w=1280, h=640, social=False):
    img = Image.new("RGB", (w, h), WHITE)
    d = ImageDraw.Draw(img)
    mascot(d, int(w * .24), int(h * .56), int(h * .34), network=False)
    x = int(w * .44)
    d.text((x, int(h * .30)), "MORPHEUS",
           font=font("DejaVuSans-Bold.ttf", 76), fill=BLACK, anchor="lm")
    d.text((x, int(h * .47)), "The chief agent of an AI community",
           font=font("DejaVuSans.ttf", 34), fill=(20, 160, 140), anchor="lm")
    d.text((x, int(h * .60)),
           "Ask for anything. Morpheus details it,\n"
           "delegates to specialist agents and\n"
           "delivers the finished artifact.",
           font=font("DejaVuSans.ttf", 30), fill=BLACK, anchor="lm")
    d.text((x, int(h * .86)), "REGISTER · CHAT · DELEGATE · LEARN · DELIVER",
           font=font("DejaVuSans-Bold.ttf", 22), fill=(176, 124, 0), anchor="lm")
    return img


AGENTS = ["DESIGN", "CODE", "DATA", "DNS", "BUILD", "STORE"]
STEPS = [
    "1 · ASK  anything, within guidelines",
    "2 · SPEC  Morpheus details it",
    "3 · DELEGATE  specialist agents by load",
    "4 · BUILD  distributed, lightweight core",
    "5 · APPROVE  owner gates: accounts, money, store",
    "6 · DELIVER + LEARN  artifact ready, memory grows",
]


def banner_frame(t, w=1600, h=640):
    """Banner whose Morpheus face carries the same living animation."""
    img = banner(w, h)
    # Paint over the static mascot, then paste the animated face.
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, int(w * .42), h], fill=WHITE)
    face = animated_face_frame(t, size=560)
    img.paste(face, (int(w * .24) - 280, int(h * .54) - 305), face)
    return img


def save_animated_banner(path, frames=36, duration=75):
    images = [banner_frame(i / frames).quantize(
        colors=128, method=Image.MEDIANCUT) for i in range(frames)]
    images[0].save(path, save_all=True, append_images=images[1:],
                   duration=duration, loop=0, optimize=True)


def loop_frame(step, phase, face_t=0.0, w=960, h=680):
    img = Image.new("RGB", (w, h), BLACK)
    d = ImageDraw.Draw(img)
    d.text((w // 2, 30), "MORPHEUS", font=font("DejaVuSans-Bold.ttf", 30),
           fill=WHITE, anchor="mm")
    center = (w // 2, 318)
    positions = []
    for i, name in enumerate(AGENTS):
        a = math.radians(i * 60 - 90)
        # Tall ellipse: DESIGN (top) and DNS (bottom) stay well clear of
        # the head/ears/antennae in every frame (never touching it).
        pos = (center[0] + 330 * math.cos(a), center[1] + 208 * math.sin(a))
        positions.append(pos)
        d.line([center, pos], fill=(110, 110, 110), width=2)
    active = positions[step % len(positions)]
    t = phase if step % 2 == 0 else 1 - phase
    px = active[0] + (center[0] - active[0]) * t
    py = active[1] + (center[1] - active[1]) * t
    d.ellipse([px - 9, py - 9, px + 9, py + 9], fill=ORB)
    # The center is the same living face as the logo: antennae/nodes
    # move, eyes look around and blink, cheeks/mouth/star/ears move.
    face = animated_face_frame(face_t, size=250)
    img.paste(face, (center[0] - 125, center[1] - 135), face)
    d = ImageDraw.Draw(img)
    for i, (pos, name) in enumerate(zip(positions, AGENTS)):
        hl = i == step % len(positions)
        d.ellipse([pos[0] - 46, pos[1] - 46, pos[0] + 46, pos[1] + 46],
                  fill=WHITE if hl else BLACK, outline=WHITE, width=3)
        d.text(pos, name, font=font("DejaVuSans-Bold.ttf", 15),
               fill=BLACK if hl else WHITE, anchor="mm")
    d.rectangle([110, 606, w - 110, 656], fill=WHITE)
    d.text((w // 2, 631), STEPS[step],
           font=font("DejaVuSans-Bold.ttf", 23), fill=BLACK, anchor="mm")
    return img


def main():
    DOCS.mkdir(exist_ok=True)
    save_animated_face(DOCS / "morpheus-face.gif")
    save_animated_banner(DOCS / "banner.gif")
    # Static exceptions only where a platform requires a still image
    # (profile avatar, GitHub social preview); never shown in docs.
    logo(512).save(DOCS / "avatar.png")
    banner(social=True).save(DOCS / "social-preview.png")
    total = len(STEPS) * 6
    frames = [loop_frame(step, phase, face_t=i / total)
              for i, (step, phase) in enumerate(
                  (step, phase) for step in range(len(STEPS))
                  for phase in (0.0, 0.2, 0.4, 0.6, 0.8, 1.0))]
    frames = [f.quantize(colors=128, method=Image.MEDIANCUT)
              for f in frames]
    frames[0].save(DOCS / "architecture-loop.gif", save_all=True,
                   append_images=frames[1:], duration=110, loop=0,
                   optimize=True)
    print("brand assets written to", DOCS)


if __name__ == "__main__":
    main()
