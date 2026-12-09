"""Generate the black-and-white explanatory loop (docs/architecture-loop.gif).

Requires Pillow; the coordinator itself has zero dependencies.
"""

import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

W, H = 960, 540
CENTER = (W // 2, 268)
AGENTS = ["DESIGN", "FRONTEND", "BACKEND", "DNS", "BUILD", "STORE"]
STEPS = [
    "1 · ASK  site, APK or iPhone app",
    "2 · SPEC  Morpheus details it",
    "3 · DELEGATE  specialist agents",
    "4 · BUILD  distributed by load",
    "5 · APPROVE  owner gates: DNS, signing, store",
    "6 · DELIVER  URL · APK · IPA · store link",
]
FONT_DIR = "/usr/share/fonts/truetype/dejavu"
TITLE = ImageFont.truetype(f"{FONT_DIR}/DejaVuSans-Bold.ttf", 34)
LABEL = ImageFont.truetype(f"{FONT_DIR}/DejaVuSans-Bold.ttf", 15)
SMALL = ImageFont.truetype(f"{FONT_DIR}/DejaVuSans.ttf", 16)
STEP = ImageFont.truetype(f"{FONT_DIR}/DejaVuSans-Bold.ttf", 24)


def agent_pos(index):
    angle = math.radians(index * 60 - 90)
    return (CENTER[0] + 320 * math.cos(angle), CENTER[1] + 132 * math.sin(angle))


def frame(step, phase):
    img = Image.new("RGB", (W, H), "black")
    draw = ImageDraw.Draw(img)
    draw.rectangle([14, 14, W - 14, H - 14], outline="white", width=2)
    draw.text((W // 2, 52), "MORPHEUS", font=TITLE,
              fill="white", anchor="mm")

    positions = [agent_pos(i) for i in range(len(AGENTS))]
    for pos in positions:
        draw.line([CENTER, pos], fill=(120, 120, 120), width=2)

    # Moving packet between the highlighted agent and the coordinator.
    active = positions[step % len(positions)]
    t = phase
    if step % 2 == 1:
        t = 1 - phase
    px = active[0] + (CENTER[0] - active[0]) * t
    py = active[1] + (CENTER[1] - active[1]) * t
    draw.ellipse([px - 9, py - 9, px + 9, py + 9], fill="white")

    # Coordinator in the center.
    draw.ellipse([CENTER[0] - 78, CENTER[1] - 78,
                  CENTER[0] + 78, CENTER[1] + 78],
                 fill="white", outline="white", width=3)
    draw.text(CENTER, "MORPHEUS\nCENTRAL AGENT", font=LABEL,
              fill="black", anchor="mm", align="center")

    for i, (pos, name) in enumerate(zip(positions, AGENTS)):
        highlight = i == step % len(positions)
        r = 44
        draw.ellipse([pos[0] - r, pos[1] - r, pos[0] + r, pos[1] + r],
                     fill="white" if highlight else "black",
                     outline="white", width=3)
        draw.text(pos, name, font=LABEL,
                  fill="black" if highlight else "white", anchor="mm")

    draw.rectangle([150, 452, W - 150, 500], fill="white")
    draw.text((W // 2, 476), STEPS[step], font=STEP,
              fill="black", anchor="mm")
    return img


def main():
    frames = []
    for step in range(len(STEPS)):
        for phase in (0.0, 0.25, 0.5, 0.75, 1.0, 1.0):
            frames.append(frame(step, phase))
    out = Path(__file__).resolve().parents[1] / "docs" / "architecture-loop.gif"
    frames[0].save(out, save_all=True, append_images=frames[1:],
                   duration=160, loop=0)
    print(f"wrote {out} ({len(frames)} frames)")


if __name__ == "__main__":
    main()
