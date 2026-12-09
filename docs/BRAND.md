# Morpheus visual identity

Morpheus has its own face: an original cute rounded little-monster
mascot — the chief/coordinator of the agent community — inside Joe's
black-and-white geometric brand system. The mascot is an original
design for this project; it does not copy any existing character.

![Morpheus logo](logo.png)

## The mascot

- **Dark brown/black rounded face/body** (`#2B1D16`) — the base.
- **Colorful highlighted facial accents** so the face stands out:
  white eyes with teal irises (`#14A08C`), coral cheeks (`#FF9E9E`),
  mint smile (`#8FE3D0`), violet horns (`#7C5CFF`), gold chief star
  and orbiting agent orbs (`#FFD166`).
- The orbiting orbs are the community: specialist agents around the
  chief, connected by geometric lines — the same language as the
  black-and-white explanatory loops.

## Assets

| Asset | Use |
| --- | --- |
| `docs/logo.svg` | Vector logo (source of truth for the mark) |
| `docs/logo.png` | 1024×1024 logo |
| `docs/avatar.png` | 512×512 avatar/profile |
| `docs/social-preview.png` | 1280×640 GitHub social preview |
| `docs/banner.png` | 1600×640 banner |
| `docs/architecture-loop.gif` | Explanatory loop, mascot in the center |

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

Black and white carry the system (backgrounds, frames, typography,
loops); color is reserved for the mascot's face and small highlights.

## Typography

- Wordmark/headings: bold geometric sans, wide letter-spacing,
  uppercase (`MORPHEUS`).
- Body: system sans (`system-ui`), plain and direct.

## Usage

- Keep the mascot's face colorful and focal; never recolor the base
  to a light tone or remove the orbiting orbs.
- On dark backgrounds use the white frame; on light backgrounds use
  the black frame. Keep clear space of one orb diameter around it.
- The persona menu (Lucy, Débora, …) changes name/voice only — the
  mascot and project identity stay Morpheus.
