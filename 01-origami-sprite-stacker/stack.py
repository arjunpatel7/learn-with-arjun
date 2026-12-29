"""End-to-end origami sprite stacker CLI: reference photos -> spinning pixel-art GIF."""

from __future__ import annotations

import argparse
from pathlib import Path

from PIL import Image

import carve
import render
import views

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".heic", ".heif"}


def collect_photos(inputs: list[Path]) -> list[Path]:
    """Expand any directory arguments into sorted image file paths."""
    photos: list[Path] = []
    for path in inputs:
        if path.is_dir():
            photos.extend(sorted(p for p in path.iterdir() if p.suffix.lower() in IMAGE_EXTS))
        elif path.is_file():
            photos.append(path)
        else:
            raise FileNotFoundError(f"Input not found: {path}")
    if not photos:
        raise ValueError("No supported image files found in input paths.")
    return photos


def default_out_dir(inputs: list[Path], sheet_path: Path | None) -> Path:
    """Derive a per-subject output directory (out/<name>) so multiple runs don't overwrite each other."""
    if sheet_path is not None:
        return Path("out") / sheet_path.stem
    first = inputs[0]
    name = first.name if first.is_dir() else first.stem
    return Path("out") / name


def _save_stage_grid(stage_views: dict[str, Image.Image], path: Path, tile: int = 256) -> None:
    """Save a 2x2 debug sheet of intermediate views on a cream canvas for easy inspection."""
    grid = Image.new("RGBA", (tile * 2, tile * 2), (244, 236, 220, 255))
    offsets = {"front": (0, 0), "back": (tile, 0), "side": (0, tile), "top": (tile, tile)}
    for name, pos in offsets.items():
        resized = stage_views[name].resize((tile, tile), Image.Resampling.LANCZOS)
        grid.alpha_composite(resized, pos)
    path.parent.mkdir(parents=True, exist_ok=True)
    grid.save(path)


def run_pipeline(
    photo_inputs: list[Path],
    out_dir: Path,
    sheet_path: Path | None = None,
    size: int = 48,
    tolerance: int = 45,
    model: str = views.DEFAULT_MODEL,
    detail: str | None = None,
    key_color: str = "magenta",
    flip_side: bool = False,
    frames: int = 36,
    fps: int = 18,
    pitch: float = 0.7,
    shade: float = 0.25,
    scale: int = 5,
    bg: str = "#F4ECDC",
) -> Path:
    """Run views -> carve -> render and return the path to the final spinning GIF."""
    out_dir.mkdir(parents=True, exist_ok=True)

    if sheet_path is not None:
        sheet = Image.open(sheet_path).convert("RGBA")
        if sheet_path.resolve() != (out_dir / "01_raw_sheet.png").resolve():
            sheet.save(out_dir / "01_raw_sheet.png")
    else:
        photos = collect_photos(photo_inputs)
        sheet = views.generate_sheet(photos, model=model, detail=detail, key_color=key_color)
        sheet.save(out_dir / "01_raw_sheet.png")

    quads = views.split_quadrants(sheet)
    _save_stage_grid(quads, out_dir / "02_quadrants.png")

    cleaned = {
        name: views._keep_main_subject(views.remove_background(im, tolerance))
        for name, im in quads.items()
    }
    _save_stage_grid(cleaned, out_dir / "03_cutouts.png")

    aligned = views.align_views(cleaned, size=size)
    views.save_views(aligned, out_dir / "04_views")

    grid = carve.carve_voxels(aligned, flip_side=flip_side)
    slices = carve.voxels_to_slices(grid, aligned, flip_side=flip_side)
    carve.save_slice_strip(slices, out_dir / "05_slices.png")

    gif_path = render.render_gif(
        slices,
        out_dir / "06_spin.gif",
        frames=frames,
        fps=fps,
        pitch=pitch,
        shade=shade,
        bg=bg,
        scale=scale,
    )
    return gif_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Turn origami photos into a spinning 3D pixel-art GIF.")
    parser.add_argument("inputs", nargs="*", type=Path, help="Photo file(s) or a folder of photos")
    parser.add_argument("--sheet", type=Path, help="Reuse an existing 2x2 sheet (skips Nano Banana API)")
    parser.add_argument("-o", "--out-dir", type=Path, help="Output directory (default: out/<subject>)")
    parser.add_argument("--size", type=int, default=48, help="Voxel grid resolution N (default: 48)")
    parser.add_argument("--tolerance", type=int, default=45, help="Background flood-fill tolerance (default: 45)")
    parser.add_argument("--detail", help="Extra subject/fold detail instructions for Nano Banana")
    parser.add_argument("--key-color", default="magenta", help="Chroma-key BG color: magenta, cyan, green, or hex")
    parser.add_argument("--flip-side", action="store_true", help="Mirror side view horizontally if object faces left")
    parser.add_argument("--model", default=views.DEFAULT_MODEL, help=f"Gemini image model (default: {views.DEFAULT_MODEL})")
    parser.add_argument("--frames", type=int, default=36, help="Rotation frames (default: 36)")
    parser.add_argument("--fps", type=int, default=18, help="GIF frame rate (default: 18)")
    parser.add_argument("--pitch", type=float, default=0.7, help="Camera pitch vertical squash (default: 0.7)")
    parser.add_argument("--shade", type=float, default=0.25, help="Bottom-to-top depth shading (default: 0.25)")
    parser.add_argument("--scale", type=int, default=5, help="Nearest-neighbor pixel upscale (default: 5)")
    parser.add_argument("--bg", default="#F4ECDC", help="GIF background hex color (default: #F4ECDC)")
    args = parser.parse_args()

    if not args.sheet and not args.inputs:
        parser.error("Provide photo file(s)/folder or pass --sheet <2x2_sheet.png>.")

    out_dir = args.out_dir or default_out_dir(args.inputs, args.sheet)
    gif = run_pipeline(
        photo_inputs=args.inputs,
        out_dir=out_dir,
        sheet_path=args.sheet,
        size=args.size,
        tolerance=args.tolerance,
        model=args.model,
        detail=args.detail,
        key_color=args.key_color,
        flip_side=args.flip_side,
        frames=args.frames,
        fps=args.fps,
        pitch=args.pitch,
        shade=args.shade,
        scale=args.scale,
        bg=args.bg,
    )
    print(f"Done! Spinning origami GIF saved to {gif}")


if __name__ == "__main__":
    main()
