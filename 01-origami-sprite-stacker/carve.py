"""Visual-hull voxel carver: turn 4 aligned orthographic views into a horizontal slice strip."""

from __future__ import annotations

import argparse
from pathlib import Path

from PIL import Image

VIEW_NAMES = ("front", "back", "side", "top")


def load_views(views_dir: Path) -> dict[str, Image.Image]:
    """Load front, back, side, and top RGBA PNGs and verify they share one square grid."""
    loaded = {name: Image.open(views_dir / f"{name}.png").convert("RGBA") for name in VIEW_NAMES}
    sizes = {im.size for im in loaded.values()}
    if len(sizes) != 1 or loaded["front"].width != loaded["front"].height:
        raise ValueError(f"All 4 views must be equal-sized squares, got {sizes}")
    return loaded


def carve_voxels(views: dict[str, Image.Image], flip_side: bool = False) -> list[list[list[bool]]]:
    """Carve an N x N x N occupancy grid by intersecting Front, Side, and Top silhouettes.

    Coordinate convention (0 <= x, y, z < N):
      x: left -> right   (front col = x, back col = N-1-x, top col = x)
      y: back -> front   (side col = y, or N-1-y if flip_side; top row = y)
      z: bottom -> top   (front/back/side row = N-1-z)
    """
    n = views["front"].width
    front_a = views["front"].getchannel("A").load()
    side_a = views["side"].getchannel("A").load()
    top_a = views["top"].getchannel("A").load()

    grid = [[[False] * n for _ in range(n)] for _ in range(n)]
    for z in range(n):
        row_z = n - 1 - z
        for y in range(n):
            col_y = (n - 1 - y) if flip_side else y
            if side_a[col_y, row_z] == 0:
                continue
            for x in range(n):
                if front_a[x, row_z] > 0 and top_a[x, y] > 0:
                    grid[z][y][x] = True
    return grid


def _sample_voxel_color(
    x: int,
    y: int,
    z: int,
    grid: list[list[list[bool]]],
    px: dict[str, object],
    n: int,
    flip_side: bool = False,
) -> tuple[int, int, int, int]:
    """Color a voxel by averaging only the views with an unobstructed line of sight to it."""
    row_z = n - 1 - z
    col_y = (n - 1 - y) if flip_side else y
    vis_top = all(not grid[zz][y][x] for zz in range(z + 1, n))
    vis_front = all(not grid[z][yy][x] for yy in range(y + 1, n))
    vis_back = all(not grid[z][yy][x] for yy in range(0, y))
    vis_side = all(not grid[z][y][xx] for xx in range(0, x)) or all(not grid[z][y][xx] for xx in range(x + 1, n))

    candidates = [
        (vis_top, px["top"][x, y]),
        (vis_front, px["front"][x, row_z]),
        (vis_back, px["back"][n - 1 - x, row_z]),
        (vis_side, px["side"][col_y, row_z]),
    ]
    visible = [rgba for exposed, rgba in candidates if exposed and rgba[3] > 0]
    if not visible:  # interior voxel: fall back to any opaque projected view
        visible = [rgba for _, rgba in candidates if rgba[3] > 0]
    if not visible:
        return (128, 128, 128, 255)
    r = sum(c[0] for c in visible) // len(visible)
    g = sum(c[1] for c in visible) // len(visible)
    b = sum(c[2] for c in visible) // len(visible)
    return (r, g, b, 255)


def voxels_to_slices(
    grid: list[list[list[bool]]],
    views: dict[str, Image.Image],
    flip_side: bool = False,
) -> list[Image.Image]:
    """Project view colors onto occupied voxels and export bottom-to-top horizontal slices."""
    n = len(grid)
    px = {name: views[name].load() for name in VIEW_NAMES}

    # Find highest non-empty z so we don't export empty air slices above the object.
    top_z = max((z for z in range(n) for y in range(n) if any(grid[z][y])), default=-1)
    if top_z < 0:
        raise ValueError("Visual-hull intersection is empty — check that views are aligned.")

    slices: list[Image.Image] = []
    for z in range(top_z + 1):
        img = Image.new("RGBA", (n, n), (0, 0, 0, 0))
        out_px = img.load()
        for y in range(n):
            for x in range(n):
                if grid[z][y][x]:
                    out_px[x, y] = _sample_voxel_color(x, y, z, grid, px, n, flip_side=flip_side)
        slices.append(img)
    return slices


def save_slice_strip(slices: list[Image.Image], output: Path) -> Path:
    """Pack bottom-to-top slices left-to-right into a single horizontal PNG strip."""
    size = slices[0].width
    strip = Image.new("RGBA", (size * len(slices), size), (0, 0, 0, 0))
    for i, layer in enumerate(slices):
        strip.paste(layer, (i * size, 0))
    output.parent.mkdir(parents=True, exist_ok=True)
    strip.save(output)
    return output


def main() -> None:
    parser = argparse.ArgumentParser(description="Carve 4 orthographic views into a 3D slice strip.")
    parser.add_argument("views_dir", type=Path, help="Directory containing front/back/side/top.png")
    parser.add_argument("-o", "--output", type=Path, default=Path("slices.png"), help="Output strip PNG")
    parser.add_argument("--flip-side", action="store_true", help="Mirror side view horizontally if object faces left")
    args = parser.parse_args()

    views = load_views(args.views_dir)
    grid = carve_voxels(views, flip_side=args.flip_side)
    slices = voxels_to_slices(grid, views, flip_side=args.flip_side)
    out = save_slice_strip(slices, args.output)
    occupied = sum(cell for layer in grid for row in layer for cell in row)
    print(f"Carved {occupied} voxels into {len(slices)} slices -> {out}")


if __name__ == "__main__":
    main()
