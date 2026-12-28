"""Sprite-stacking renderer: turn a horizontal strip of slices into a spinning GIF."""

from __future__ import annotations

import argparse
import math
from pathlib import Path

from PIL import Image, ImageColor, ImageDraw


def load_slices(path: Path) -> list[Image.Image]:
    """Split a horizontal slice strip (width = N * height) into bottom-to-top RGBA slices."""
    strip = Image.open(path).convert("RGBA")
    width, size = strip.size
    if width < size or width % size != 0:
        raise ValueError(f"Expected horizontal strip with width = N * height, got {width}x{size}")
    return [strip.crop((i * size, 0, (i + 1) * size, size)) for i in range(width // size)]


def make_demo_slices(size: int = 24, layers: int = 22) -> list[Image.Image]:
    """Build a small colored 3D pagoda/tower slice stack to test the 3D illusion."""
    slices: list[Image.Image] = []
    c = size // 2
    for z in range(layers):
        img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        if z < 3:  # stone base plinth
            d.rectangle((c - 8, c - 8, c + 7, c + 7), fill=(214, 198, 174, 255))
        elif z < 11:  # main body with distinct front door & side windows
            d.rectangle((c - 6, c - 6, c + 5, c + 5), fill=(242, 232, 213, 255))
            if z < 8:
                d.rectangle((c - 2, c + 4, c + 1, c + 5), fill=(196, 86, 54, 255))  # front door
            if 5 <= z < 9:
                d.rectangle((c + 4, c - 2, c + 5, c + 1), fill=(72, 146, 178, 255))  # side window
                d.rectangle((c - 6, c - 2, c - 5, c + 1), fill=(233, 162, 59, 255))  # other window
        else:  # overhanging tapered origami roof
            r = max(1, 9 - (z - 11))
            color = (48, 114, 74, 255) if (z - 11) % 2 == 0 else (62, 138, 90, 255)
            d.rectangle((c - r, c - r, c + r - 1, c + r - 1), fill=color)
        slices.append(img)
    return slices


def _pad_square(img: Image.Image, target: int) -> Image.Image:
    """Center an image in a target x target transparent square so rotation never wobbles."""
    canvas = Image.new("RGBA", (target, target), (0, 0, 0, 0))
    offset = (target - img.width) // 2
    canvas.paste(img, (offset, offset))
    return canvas


def _shade_layer(img: Image.Image, factor: float) -> Image.Image:
    """Darken RGB channels by factor while preserving alpha."""
    if factor >= 0.999:
        return img
    r, g, b, a = img.split()
    lut = [int(v * factor) for v in range(256)]
    return Image.merge("RGBA", (r.point(lut), g.point(lut), b.point(lut), a))


def render_frame(
    padded_slices: list[Image.Image],
    angle: float,
    pitch: float = 0.7,
    layer_step: float = 1.0,
    shade: float = 0.25,
    bg_color: tuple[int, int, int] = (244, 236, 220),
    scale: int = 6,
) -> Image.Image:
    """Render one frame at rotation angle (degrees) by stacking rotated, squashed slices."""
    diag = padded_slices[0].width
    sq_h = max(1, round(diag * pitch))
    n = len(padded_slices)
    stack_h = math.ceil((n - 1) * layer_step)
    pad = 4

    cw = diag + 2 * pad
    ch = sq_h + stack_h + 2 * pad + 2  # +2 px room for ground drop shadow
    frame = Image.new("RGBA", (cw, ch), (*bg_color, 255))
    base_y = pad + stack_h

    # Rotate and squash each slice once so we can reuse silhouettes for the ground shadow.
    transformed: list[Image.Image] = []
    shadow_alpha = Image.new("L", (diag, sq_h), 0)
    for layer in padded_slices:
        rotated = layer.rotate(angle, resample=Image.Resampling.NEAREST, expand=False)
        squashed = rotated.resize((diag, sq_h), resample=Image.Resampling.NEAREST)
        transformed.append(squashed)
        # Union every slice's footprint onto the ground plane for a rotation-synced shadow.
        a = squashed.getchannel("A")
        shadow_alpha.paste(a, (0, 0), a)

    shadow_alpha = shadow_alpha.point(lambda v: int(v * 0.22))
    shadow = Image.new("RGBA", (diag, sq_h), (24, 32, 28, 0))
    shadow.putalpha(shadow_alpha)
    frame.alpha_composite(shadow, (pad, base_y + 2))

    # Stamp slices bottom-to-top with subtle height shading.
    for i, layer in enumerate(transformed):
        height_t = i / max(1, n - 1)
        shaded = _shade_layer(layer, 1.0 - shade * (1.0 - height_t))
        y = base_y - round(i * layer_step)
        frame.alpha_composite(shaded, (pad, y))

    rgb = frame.convert("RGB")
    if scale > 1:
        rgb = rgb.resize((cw * scale, ch * scale), resample=Image.Resampling.NEAREST)
    return rgb


def render_gif(
    slices: list[Image.Image],
    output: Path,
    frames: int = 36,
    fps: int = 18,
    pitch: float = 0.7,
    layer_step: float = 1.0,
    shade: float = 0.25,
    bg: str = "#F4ECDC",
    scale: int = 6,
) -> Path:
    """Render a full 360-degree looping sprite-stack GIF."""
    size = slices[0].width
    diag = math.ceil(size * math.sqrt(2)) + 2
    padded = [_pad_square(s, diag) for s in slices]
    bg_color = ImageColor.getrgb(bg)[:3]

    images = [
        render_frame(padded, i * (360.0 / frames), pitch, layer_step, shade, bg_color, scale)
        for i in range(frames)
    ]
    paletted = [
        img.quantize(colors=256, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
        for img in images
    ]
    output.parent.mkdir(parents=True, exist_ok=True)
    paletted[0].save(
        output,
        save_all=True,
        append_images=paletted[1:],
        duration=round(1000 / fps),
        loop=0,
        disposal=2,
    )
    return output


def main() -> None:
    parser = argparse.ArgumentParser(description="Render a sprite-stack slice strip into a spinning GIF.")
    parser.add_argument("input", nargs="?", type=Path, help="Horizontal slice-strip PNG (omit with --demo)")
    parser.add_argument("-o", "--output", type=Path, help="Output GIF path")
    parser.add_argument("--demo", action="store_true", help="Render the built-in 3D demo shape")
    parser.add_argument("--frames", type=int, default=36, help="Number of rotation frames (default: 36)")
    parser.add_argument("--fps", type=int, default=18, help="Playback frame rate (default: 18)")
    parser.add_argument("--pitch", type=float, default=0.7, help="Vertical squash ratio (default: 0.7)")
    parser.add_argument("--step", type=float, default=1.0, help="Vertical pixels per slice (default: 1.0)")
    parser.add_argument("--shade", type=float, default=0.25, help="Bottom-to-top depth shading 0..1 (default: 0.25)")
    parser.add_argument("--scale", type=int, default=6, help="Nearest-neighbor pixel upscale (default: 6)")
    parser.add_argument("--bg", default="#F4ECDC", help="Background hex color (default: #F4ECDC)")
    args = parser.parse_args()

    if args.demo:
        slices = make_demo_slices()
        output = args.output or Path("demo_spin.gif")
    elif args.input:
        slices = load_slices(args.input)
        output = args.output or args.input.with_suffix(".gif")
    else:
        parser.error("Provide an input slice-strip PNG or pass --demo.")

    out = render_gif(slices, output, args.frames, args.fps, args.pitch, args.step, args.shade, args.bg, args.scale)
    print(f"Rendered {len(slices)} slices ({args.frames} frames) -> {out}")


if __name__ == "__main__":
    main()
