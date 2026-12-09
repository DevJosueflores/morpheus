"""Generate Morpheus brand assets (requires Pillow; core has zero deps).

Original mascot: a cute rounded little monster chief with a colorful
face as the focal point inside Joe's black-and-white geometric brand
system. Not based on any existing character.
Outputs: docs/logo.png, docs/avatar.png, docs/social-preview.png,
docs/banner.png, docs/architecture-loop.gif.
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


def mascot(draw, cx, cy, r):
    """Draw the Morpheus mascot centered at (cx, cy), face radius r."""
    # Orbiting agent orbs (the community he coordinates).
    for i in range(6):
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
    img = Image.new("RGB", (size, size), BLACK)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([size * .04] * 2 + [size * .96] * 2,
                        radius=size * .12, outline=WHITE, width=size // 64)
    mascot(d, size // 2, int(size * .42), int(size * .235))
    d.text((size // 2, int(size * .88)), "MORPHEUS",
           font=font("DejaVuSans-Bold.ttf", size // 11), fill=WHITE,
           anchor="mm")
    return img


def banner(w=1280, h=640, social=False):
    img = Image.new("RGB", (w, h), BLACK)
    d = ImageDraw.Draw(img)
    d.rectangle([16, 16, w - 16, h - 16], outline=WHITE, width=3)
    mascot(d, int(w * .24), h // 2, int(h * .27))
    x = int(w * .44)
    d.text((x, int(h * .30)), "MORPHEUS",
           font=font("DejaVuSans-Bold.ttf", 76), fill=WHITE, anchor="lm")
    d.text((x, int(h * .47)), "The chief agent of an AI community",
           font=font("DejaVuSans.ttf", 34), fill=(143, 227, 208), anchor="lm")
    d.text((x, int(h * .60)),
           "Ask for anything. Morpheus details it,\n"
           "delegates to specialist agents and\n"
           "delivers the finished artifact.",
           font=font("DejaVuSans.ttf", 30), fill=WHITE, anchor="lm")
    d.text((x, int(h * .86)), "REGISTER · CHAT · DELEGATE · LEARN · DELIVER",
           font=font("DejaVuSans-Bold.ttf", 22), fill=ORB, anchor="lm")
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


def loop_frame(step, phase, w=960, h=540):
    img = Image.new("RGB", (w, h), BLACK)
    d = ImageDraw.Draw(img)
    d.rectangle([14, 14, w - 14, h - 14], outline=WHITE, width=2)
    d.text((w // 2, 50), "MORPHEUS", font=font("DejaVuSans-Bold.ttf", 34),
           fill=WHITE, anchor="mm")
    center = (w // 2, 262)
    positions = []
    for i, name in enumerate(AGENTS):
        a = math.radians(i * 60 - 90)
        pos = (center[0] + 330 * math.cos(a), center[1] + 130 * math.sin(a))
        positions.append(pos)
        d.line([center, pos], fill=(110, 110, 110), width=2)
    active = positions[step % len(positions)]
    t = phase if step % 2 == 0 else 1 - phase
    px = active[0] + (center[0] - active[0]) * t
    py = active[1] + (center[1] - active[1]) * t
    d.ellipse([px - 9, py - 9, px + 9, py + 9], fill=ORB)
    mascot(d, center[0], center[1], 62)
    for i, (pos, name) in enumerate(zip(positions, AGENTS)):
        hl = i == step % len(positions)
        d.ellipse([pos[0] - 46, pos[1] - 46, pos[0] + 46, pos[1] + 46],
                  fill=WHITE if hl else BLACK, outline=WHITE, width=3)
        d.text(pos, name, font=font("DejaVuSans-Bold.ttf", 15),
               fill=BLACK if hl else WHITE, anchor="mm")
    d.rectangle([110, 452, w - 110, 502], fill=WHITE)
    d.text((w // 2, 477), STEPS[step],
           font=font("DejaVuSans-Bold.ttf", 23), fill=BLACK, anchor="mm")
    return img


def main():
    DOCS.mkdir(exist_ok=True)
    logo().save(DOCS / "logo.png")
    logo(512).save(DOCS / "avatar.png")
    banner(social=True).save(DOCS / "social-preview.png")
    banner(1600, 640).save(DOCS / "banner.png")
    frames = [loop_frame(step, phase) for step in range(len(STEPS))
              for phase in (0.0, 0.25, 0.5, 0.75, 1.0, 1.0)]
    frames[0].save(DOCS / "architecture-loop.gif", save_all=True,
                   append_images=frames[1:], duration=160, loop=0)
    print("brand assets written to", DOCS)


if __name__ == "__main__":
    main()
