"""Turn reference photos of an object into 4 aligned orthographic pixel-art views."""

from __future__ import annotations

import argparse
from collections import deque
from io import BytesIO
from pathlib import Path
from statistics import median

from PIL import Image, ImageOps
import pillow_heif

pillow_heif.register_heif_opener()

DEFAULT_MODEL = "gemini-nano-banana-3"
VIEW_NAMES = ("front", "back", "side", "top")
KEY_COLORS = {
    "magenta": "bright magenta (#FF00FF)",
    "cyan": "bright cyan (#00FFFF)",
    "green": "bright lime green (#00FF00)",
}

TURNAROUND_PROMPT = """\
Using ALL provided reference photos of this physical origami object (which may include
front, side, back, top, and extra close-up or underside detail shots), draw ONLY the
primary foreground origami object itself (omit any hands, fingers, desk, or other
background objects) as a clean 2x2 orthographic pixel-art turnaround sheet on a flat
solid {key_color} background with NO borders, NO dividing lines, NO text labels, and
NO drop shadows.

Exact 2x2 quadrant layout (strict orthographic projection, zero perspective):
- Top-left: FRONT view (straight-on)
- Top-right: BACK view (exact opposite of front, same scale)
- Bottom-left: SIDE profile view (object facing RIGHT — front on the right, back on the left, same height/scale as front)
- Bottom-right: TOP view looking straight down (front facing DOWNWARD, back at top, matching width/depth)

Use crisp, clean pixel-art shading with consistent colors, folds, and proportions across all four views.
"""


def build_prompt(detail: str | None = None, key_color: str = "magenta") -> str:
    """Format the Nano Banana turnaround prompt with chosen key color and optional detail notes."""
    color_desc = KEY_COLORS.get(key_color.lower(), key_color)
    prompt = TURNAROUND_PROMPT.format(key_color=color_desc)
    if detail:
        prompt += f"\nAdditional detail instructions (preserve faithfully across views):\n{detail.strip()}\n"
    return prompt


def _load_photo(path: Path, max_dim: int = 1024) -> Image.Image:
    """Open a photo (including iPhone HEIC), fix EXIF rotation, and cap upload size."""
    img = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
    img.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)
    return img


def generate_sheet(
    photo_paths: list[Path],
    model: str = DEFAULT_MODEL,
    detail: str | None = None,
    key_color: str = "magenta",
) -> Image.Image:
    """Call the Gemini Nano Banana API once to generate a 2x2 orthographic sheet."""
    from google import genai
    from google.genai import types

    photos = [_load_photo(p) for p in photo_paths]
    prompt = build_prompt(detail=detail, key_color=key_color)
    client = genai.Client()  # reads GEMINI_API_KEY from the environment
    response = client.models.generate_content(
        model=model,
        contents=[prompt, *photos],
        config=types.GenerateContentConfig(
            response_modalities=["IMAGE"],
            image_config=types.ImageConfig(aspect_ratio="1:1"),
        ),
    )
    for part in response.parts or []:
        if part.inline_data and part.inline_data.data:
            return Image.open(BytesIO(part.inline_data.data)).convert("RGBA")
    raise RuntimeError("Nano Banana response did not contain an image.")


def split_quadrants(sheet: Image.Image, trim_ratio: float = 0.02) -> dict[str, Image.Image]:
    """Split a 2x2 turnaround sheet into front, back, side, and top images."""
    w, h = sheet.size
    mx, my = w // 2, h // 2
    boxes = {
        "front": (0, 0, mx, my),
        "back": (mx, 0, w, my),
        "side": (0, my, mx, h),
        "top": (mx, my, w, h),
    }
    views: dict[str, Image.Image] = {}
    for name, (x0, y0, x1, y1) in boxes.items():
        dx = int((x1 - x0) * trim_ratio)
        dy = int((y1 - y0) * trim_ratio)
        views[name] = sheet.crop((x0 + dx, y0 + dy, x1 - dx, y1 - dy)).convert("RGBA")
    return views


def _estimate_bg_color(img: Image.Image) -> tuple[int, int, int]:
    """Sample corner pixels to robustly detect the flat background RGB."""
    w, h = img.size
    corners = [img.getpixel(pt)[:3] for pt in ((0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1))]
    return tuple(int(median(c[ch] for c in corners)) for ch in range(3))


def remove_background(img: Image.Image, tolerance: int = 45) -> Image.Image:
    """Edge-seeded flood-fill background removal so interior colors stay untouched."""
    out = img.convert("RGBA")
    w, h = out.size
    px = out.load()
    bg = _estimate_bg_color(out)

    def is_bg(x: int, y: int) -> bool:
        r, g, b, a = px[x, y]
        if a == 0:
            return True
        return max(abs(r - bg[0]), abs(g - bg[1]), abs(b - bg[2])) <= tolerance

    visited = bytearray(w * h)
    queue: deque[tuple[int, int]] = deque()
    for x in range(w):
        for y in (0, h - 1):
            if is_bg(x, y):
                visited[y * w + x] = 1
                queue.append((x, y))
    for y in range(1, h - 1):
        for x in (0, w - 1):
            if is_bg(x, y):
                visited[y * w + x] = 1
                queue.append((x, y))

    while queue:
        x, y = queue.popleft()
        px[x, y] = (0, 0, 0, 0)
        for nx, ny in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
            if 0 <= nx < w and 0 <= ny < h:
                idx = ny * w + nx
                if not visited[idx] and is_bg(nx, ny):
                    visited[idx] = 1
                    queue.append((nx, ny))

    # For saturated chroma-key backgrounds (#FF00FF, #00FFFF, #00FF00), also clear enclosed
    # interior gaps (e.g., between arms or under a snout) and 1-px anti-aliased rim fringe.
    if max(bg) - min(bg) >= 150:
        for y in range(h):
            for x in range(w):
                r, g, b, a = px[x, y]
                if a > 0 and max(abs(r - bg[0]), abs(g - bg[1]), abs(b - bg[2])) <= tolerance:
                    px[x, y] = (0, 0, 0, 0)
        # Defringe: drop 1-px border pixels tinted toward the key color so BOX downscaling stays clean.
        fringe_tol = min(200, tolerance * 3)
        to_clear: list[tuple[int, int]] = []
        for y in range(h):
            for x in range(w):
                r, g, b, a = px[x, y]
                if a == 0:
                    continue
                touches_bg = any(
                    not (0 <= nx < w and 0 <= ny < h) or px[nx, ny][3] == 0
                    for nx, ny in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1))
                )
                if touches_bg and max(abs(r - bg[0]), abs(g - bg[1]), abs(b - bg[2])) <= fringe_tol:
                    to_clear.append((x, y))
        for x, y in to_clear:
            px[x, y] = (0, 0, 0, 0)
    return out


def _keep_main_subject(img: Image.Image) -> Image.Image:
    """Drop detached text labels or specks by keeping only the largest opaque region."""
    w, h = img.size
    px = img.load()
    visited = bytearray(w * h)
    largest: list[tuple[int, int]] = []

    for sy in range(h):
        for sx in range(w):
            if visited[sy * w + sx] or px[sx, sy][3] == 0:
                continue
            comp: list[tuple[int, int]] = []
            queue: deque[tuple[int, int]] = deque([(sx, sy)])
            visited[sy * w + sx] = 1
            while queue:
                x, y = queue.popleft()
                comp.append((x, y))
                for nx, ny in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
                    if 0 <= nx < w and 0 <= ny < h:
                        idx = ny * w + nx
                        if not visited[idx] and px[nx, ny][3] > 0:
                            visited[idx] = 1
                            queue.append((nx, ny))
            if len(comp) > len(largest):
                largest = comp

    out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    out_px = out.load()
    for x, y in largest:
        out_px[x, y] = px[x, y]
    return out


def align_views(views: dict[str, Image.Image], size: int = 32) -> dict[str, Image.Image]:
    """Scale all 4 views with one shared factor and align them on a clean pixel grid."""
    cropped: dict[str, Image.Image] = {}
    for name in VIEW_NAMES:
        bbox = views[name].getbbox()
        if bbox is None:
            raise ValueError(f"View '{name}' is completely empty after background removal.")
        cropped[name] = views[name].crop(bbox)

    # One shared scale preserves true relative proportions across Front, Back, Side, and Top.
    max_extent = max(max(im.width, im.height) for im in cropped.values())
    scale = (size - 2) / max_extent

    aligned: dict[str, Image.Image] = {}
    for name, im in cropped.items():
        nw = max(1, round(im.width * scale))
        nh = max(1, round(im.height * scale))
        small = im.resize((nw, nh), resample=Image.Resampling.BOX)
        # Harden alpha to crisp 0 or 255 pixels so silhouettes are clean for voxel carving.
        r, g, b, a = small.split()
        small = Image.merge("RGBA", (r, g, b, a.point(lambda v: 255 if v >= 128 else 0)))

        canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        x = (size - nw) // 2
        y = (size - nh) // 2 if name == "top" else (size - 1 - nh)  # ground-align vertical views
        canvas.paste(small, (x, y), small)
        aligned[name] = canvas
    return aligned


def save_views(views: dict[str, Image.Image], out_dir: Path, preview_scale: int = 8) -> Path:
    """Write front/back/side/top PNGs plus an upscaled 2x2 preview sheet."""
    out_dir.mkdir(parents=True, exist_ok=True)
    for name in VIEW_NAMES:
        views[name].save(out_dir / f"{name}.png")

    size = views["front"].width
    grid = Image.new("RGBA", (size * 2, size * 2), (244, 236, 220, 255))
    offsets = {"front": (0, 0), "back": (size, 0), "side": (0, size), "top": (size, size)}
    for name, pos in offsets.items():
        grid.alpha_composite(views[name], pos)
    preview = grid.resize((size * 2 * preview_scale, size * 2 * preview_scale), Image.Resampling.NEAREST)
    preview_path = out_dir / "preview_2x2.png"
    preview.save(preview_path)
    return preview_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate and align 4 orthographic pixel-art views.")
    parser.add_argument("photos", nargs="*", type=Path, help="Reference photo(s) of the object")
    parser.add_argument("--sheet", type=Path, help="Reuse an existing 2x2 turnaround sheet (skips API call)")
    parser.add_argument("-o", "--out-dir", type=Path, default=Path("views"), help="Output directory (default: views)")
    parser.add_argument("--size", type=int, default=32, help="Target pixel-grid size (default: 32)")
    parser.add_argument("--tolerance", type=int, default=45, help="Background color tolerance 0..255 (default: 45)")
    parser.add_argument("--detail", help="Extra subject/fold detail instructions for Nano Banana")
    parser.add_argument("--key-color", default="magenta", help="Chroma-key BG color: magenta, cyan, green, or hex")
    parser.add_argument("--model", default=DEFAULT_MODEL, help=f"Gemini image model (default: {DEFAULT_MODEL})")
    args = parser.parse_args()

    if args.sheet:
        sheet = Image.open(args.sheet).convert("RGBA")
    elif args.photos:
        sheet = generate_sheet(args.photos, model=args.model, detail=args.detail, key_color=args.key_color)
        args.out_dir.mkdir(parents=True, exist_ok=True)
        sheet.save(args.out_dir / "raw_sheet.png")
    else:
        parser.error("Provide reference photo(s) or pass --sheet <2x2_sheet.png>.")

    raw_views = split_quadrants(sheet)
    clean_views = {
        name: _keep_main_subject(remove_background(im, args.tolerance))
        for name, im in raw_views.items()
    }
    aligned = align_views(clean_views, size=args.size)
    preview = save_views(aligned, args.out_dir)
    print(f"Saved 4 aligned {args.size}x{args.size} views to {args.out_dir} (preview: {preview})")


if __name__ == "__main__":
    main()
