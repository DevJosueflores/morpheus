# Morpheus visual identity

Morpheus has its own face: an original cute rounded little-monster
mascot — the chief/coordinator of the agent community. The logo is
the face only, on a transparent background: no square, frame,
wordmark or black background. The mascot is an original design for
this project; it does not copy any existing character.

![Morpheus animated face logo](morpheus-face.gif)

The animated logo is drawn frame by frame by code
(`tools/make_brand.py`), not an embedded video: antennae and small
nodes move around him, his eyes look around and blink, and his
cheeks, mouth, forehead star and ears move subtly.

## The mascot

- **Dark brown/black rounded face/body** (`#2B1D16`) — the base.
- **Colorful highlighted facial accents** so the face stands out:
  white eyes with teal irises (`#14A08C`), coral cheeks (`#FF9E9E`),
  mint smile (`#8FE3D0`), violet horns (`#7C5CFF`), gold chief star
  and orbiting agent orbs (`#FFD166`).
- Antennae with gold tips and small moving nodes around the face
  suggest the agent community he coordinates, without a frame or a
  surrounding network diagram in the logo itself.

## Assets

| Asset | Use |
| --- | --- |
| `docs/morpheus-face.gif` | 640×640 animated face logo, transparent (README top) |
| `docs/morpheus-face.svg` | Animated vector face logo, transparent |
| `docs/logo.svg` | Animated vector logo (same living face) |
| `docs/banner.gif` | 1600×640 animated banner, living face |
| `docs/architecture-loop.gif` | Explanatory loop; the Morpheus face in the center carries the same animation |
| `docs/avatar.png` | 512×512 static avatar — platform-required still only, never displayed in README/docs |
| `docs/social-preview.png` | 1280×640 static GitHub social preview — platform-required still only, never displayed in README/docs |

Everywhere the Morpheus face appears in this directory — README,
docs, explanatory loop, banner, SVG logo and the web chat — it moves
with the same animation: antennae/nodes sway and orbit, eyes look
around and blink, cheeks, mouth, star and ears move subtly. The only
static faces are `avatar.png` and `social-preview.png`, kept solely
because profile/social platforms require still images.

Regenerate the raster assets with `python3 tools/make_brand.py`
(requires Pillow; the Morpheus core itself has zero dependencies).

## Colors

| Role | Color |
| --- | --- |
| Brand black | `#0A0A0A` |
| Brand white | `#FFFFFF` |
| Mascot base (dark brown) | `#2B1D16` |
| Face accent mint | `#8FE3D0` |
| Horn violet | `#7C5CFF` |
| Cheek coral | `#FF9E9E` |
| Orb/star gold | `#FFD166` |
| Iris teal | `#14A08C` |

Color is reserved for the mascot's face, antennae/nodes and small
highlights; the logo itself never sits inside a square or frame.

## Typography

- Wordmark/headings: bold geometric sans, wide letter-spacing,
  uppercase (`MORPHEUS`).
- Body: system sans (`system-ui`), plain and direct.

## Usage

- Keep the mascot's face colorful and focal; never recolor the base
  to a light tone.
- Show the logo as the face only on transparency — no square, frame,
  wordmark or black background around it. Keep clear space around
  the antennae and moving nodes.
- Never display a static Morpheus face in the directory: use the
  animated GIF/SVG (or the chat's animated inline SVG). Static
  avatar/social-preview files exist only for platforms that require
  still images.
- The persona menu (Lucy, Débora, …) changes name/voice only — the
  mascot and project identity stay Morpheus.
