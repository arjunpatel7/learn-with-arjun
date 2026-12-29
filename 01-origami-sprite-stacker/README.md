# 01 — Origami Sprite Stacker

Turn photos of any physical origami into a rotating pseudo-3D pixel-art **GIF** using **sprite stacking** (inspired by [SpriteCook's sprite stacking guide](https://www.spritecook.ai/blog/sprite-stacking-pixel-art)).

## How It Works

A sprite stack is a 3D object sliced into flat horizontal pixel layers (like a loaf of bread) and drawn bottom-to-top with a tiny vertical offset, slight vertical pitch squash, and uniform per-slice 2D rotation.

```text
Origami Photos      Nano Banana (1 API call)        Visual-Hull Carving           Sprite Stacker
(any object)   ──▶  4 aligned ortho views     ──▶   3D voxel grid (x,y,z)   ──▶   slices.png ──▶ spin.gif
                    [Front][Back][Side][Top]        keep voxel iff inside         rotate each slice by θ,
                    on flat solid background        Front ∩ Side ∩ Top            stack bottom→top + squash
```

1. **Photos → 4 orthographic views:** One Nano Banana call turns your reference photos into a `2×2` orthographic turnaround sheet (`Front`, `Back`, `Side`, `Top`) on a flat solid background so scale, style, and colors stay consistent across angles.
2. **Views → 3D slices (visual-hull carving):** Intersect the `Front`, `Side`, and `Top` silhouettes in a `32×32×32` (or `48×48×48`) voxel grid, color each surface voxel from its matching view, and export horizontal layers side-by-side as `slices.png`.
3. **Slices → spinning GIF:** For each angle `θ` (`0° → 360°`), rotate every slice by `θ`, squash vertically for camera pitch, stamp bottom-to-top with a subtle drop shadow, and save a looping `.gif`.

## Plan

Built as **four small, standalone scripts (~60–100 lines each)** — one concept per file so every piece is easy to read, test, and understand on its own:

1. **`render.py` — The Fake-3D Renderer**  
   Takes any horizontal slice-strip PNG and renders a looping spinning **GIF** (per-slice 2D rotation, camera pitch squash, and a drop shadow). Includes a built-in geometric demo shape so you can verify the 3D illusion right away.
2. **`views.py` — Reference Photos → Orthographic Views**  
   Sends reference photos of a real object to the Nano Banana API to generate a consistent `2×2` orthographic pixel-art sheet (`Front`, `Back`, `Side`, `Top`), removes the background, aligns the views, and downscales them to a clean pixel grid.
3. **`carve.py` — Flat Views → 3D Slices**  
   Carves a 3D voxel grid by intersecting the `Front`, `Side`, and `Top` silhouettes, projects colors onto the visible surfaces from all four views, and exports the horizontal layers as a single slice-strip PNG (`slices.png`).
4. **`stack.py` — End-to-End CLI**  
   Connects the whole pipeline into one command (`photos/ → spin.gif`) with clean defaults for grid size, shading, and camera pitch so you can drop in photos of any origami and get a spinning sprite out.

## How to Run

Requires Python 3.10+ and [`uv`](https://docs.astral.sh/uv/) (or `pip install -e .`). Set `GEMINI_API_KEY` in your shell or repo `.env` for the Nano Banana turnaround step.

```bash
cd 01-origami-sprite-stacker

# 1. End-to-end: folder of origami photos -> out/<subject>/06_spin.gif (+ numbered debug stages)
uv run --env-file ../.env stack.py photos/ori-bear --size 48 --key-color cyan \
  --detail "Brown origami bear with dark charcoal snout holding a crimson-red heart"

# 2. Or reuse a previously generated 2x2 sheet (skips the API call; add --flip-side if side faces left)
uv run stack.py --sheet out/ori-bear/01_raw_sheet.png -o out/ori-bear --size 48 --flip-side

# 3. Run any stage standalone:
uv run render.py --demo -o demo_spin.gif                   # built-in 3D pagoda demo
uv run --env-file ../.env views.py photos/*.HEIC -o views  # photos -> 4 aligned views
uv run carve.py views/ -o slices.png                       # 4 views -> 3D slice strip
uv run render.py slices.png -o spin.gif                    # slice strip -> spinning GIF
```

## Key Takeaways

*(To be filled in after building and quizzing with Shikhu.)*
