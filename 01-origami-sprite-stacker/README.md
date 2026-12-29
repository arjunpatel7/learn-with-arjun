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

## Scripts

Built as **four small, standalone Python scripts** — one concept per file so every piece is easy to read, run, and debug on its own:

1. **`render.py` — The Fake-3D Renderer**  
   Takes any horizontal slice-strip PNG (`width = N × height`) and renders a looping spinning **GIF** with diagonal square padding (preventing corner clipping and 1 px wobble), per-slice 2D rotation, camera pitch squash, a rotation-synced ground drop shadow, bottom-to-top depth shading, and crisp nearest-neighbor upscaling. Includes a built-in 22-layer pagoda demo (`--demo`).
2. **`views.py` — Reference Photos → Orthographic Views**  
   Loads reference photos (including iPhone `.HEIC` with EXIF rotation fixing) and sends them to Gemini Nano Banana (`gemini-nano-banana-3`) in one `1:1` call to produce a `2×2` orthographic turnaround sheet (`front`, `back`, `side`, `top`). Supports `--detail` for extra subject/fold instructions and `--key-color` (`magenta`, `cyan`, `green`, or hex) to contrast with any paper color. Splits quadrants (2% seam trim), removes flat chroma-key backgrounds via edge-seeded BFS flood-fill + enclosed-hole clearing + 1-px rim defringing, keeps the largest connected subject (stripping stray labels), and aligns all 4 views onto one shared pixel grid.
3. **`carve.py` — Flat Views → 3D Slices**  
   Carves an `N×N×N` voxel grid by intersecting `Front ∩ Side ∩ Top` silhouettes (`front[x, N-1-z]`, `side[y, N-1-z]`, `top[x, y]`; supports `--flip-side` if a side profile faces left), colors each voxel using unobstructed line-of-sight visibility to the cube boundary from all four views, trims empty air layers above the object, and exports horizontal slices side-by-side as `slices.png`.
4. **`stack.py` — End-to-End CLI**  
   Connects `views.py → carve.py → render.py` into one command (`photos/<subject>/ → out/<subject>/06_spin.gif`) with per-subject output directories for clean multi-run workflows, `--sheet` reuse to iterate locally with zero extra API calls, and numbered intermediate debug outputs at every step.

## How to Run

Requires Python 3.10+ and [`uv`](https://docs.astral.sh/uv/) (or `pip install -e .`). Set `GEMINI_API_KEY` in your shell or repo `.env` for the Nano Banana turnaround step.

```bash
cd 01-origami-sprite-stacker

# 1. End-to-end: folder of origami photos -> out/<subject>/06_spin.gif (+ numbered debug stages)
uv run --env-file ../.env stack.py photos/ori-bear --size 48 --key-color cyan \
  --detail "Brown origami bear with dark charcoal snout holding a crimson-red heart"

# 2. Reuse an existing 2x2 sheet to tweak size/orientation/rendering for free (no API call)
uv run stack.py --sheet out/ori-bear/01_raw_sheet.png -o out/ori-bear --size 48 --flip-side

# 3. Run any stage standalone:
uv run render.py --demo -o demo_spin.gif                   # built-in 3D pagoda demo
uv run --env-file ../.env views.py photos/*.HEIC -o views  # photos -> 4 aligned views
uv run carve.py views/ -o slices.png                       # 4 views -> 3D slice strip
uv run render.py slices.png -o spin.gif                    # slice strip -> spinning GIF
```

### Saved Intermediate Outputs (`out/<subject>/`)

Every `stack.py` run automatically writes numbered debug artifacts (gitignored) into `out/<subject>/` so you can inspect any step:

| File | Stage | What to check |
| :--- | :--- | :--- |
| `01_raw_sheet.png` | `views.generate_sheet()` | Consistent proportions, clean chroma-key background, side profile facing right |
| `02_quadrants.png` | `views.split_quadrants()` | Clean `2×2` split with seams trimmed |
| `03_cutouts.png` | `views.remove_background()` + `_keep_main_subject()` | No trapped background pockets, rim halos, or stray text labels |
| `04_views/` | `views.align_views()` | `front/back/side/top.png` + `preview_2x2.png` on a shared `N×N` pixel grid |
| `05_slices.png` | `carve.voxels_to_slices()` | Bottom-to-top horizontal voxel cross-sections |
| `06_spin.gif` | `render.render_gif()` | Final looping pseudo-3D pixel-art GIF |

### Useful Flags (`stack.py`)

- `--size 48` — Voxel grid resolution (`32` = chunky retro, `48`–`64` = sharper paper folds).
- `--key-color magenta|cyan|green` — Pick a chroma-key background opposite your origami's paper colors (`magenta` for green/yellow, `cyan` for red/brown/orange, `green` for pink/purple).
- `--detail "..."` — Extra subject/fold instructions appended to the Nano Banana prompt (useful for intricate multi-color models or ignoring background clutter).
- `--flip-side` — Mirrors the side view horizontally if Nano Banana drew the profile facing left.
- `--sheet <path>` — Reuses a previously generated `01_raw_sheet.png` without calling the API.
- `--pitch 0.7`, `--shade 0.25`, `--scale 5`, `--frames 36`, `--fps 18`, `--bg "#F4ECDC"` — Renderer tuning.

## Key Takeaways

- **Pad before rotating (`diag = ceil(size × √2) + 2`):** Pre-padding every slice into a fixed diagonal square lets `rotate(..., expand=False)` preserve all corners at 45° while keeping the rotation center locked with zero 1 px wobble.
- **Step order creates the 3D illusion:** Rotate in flat 2D *before* vertical pitch-squash (otherwise the squashed shape spins like a propeller), composite the ground shadow *first*, and stamp slices bottom-to-top (painter's algorithm) so higher layers naturally occlude lower ones.
- **Orthographic visual-hull carving = drop one coordinate:** With aligned orthographic views on a shared `N×N` grid, projecting voxel `(x, y, z)` requires no camera matrices — just three array lookups (`front[x, N-1-z]`, `side[y, N-1-z]`, `top[x, y]`).
- **Chroma-key cleanup needs both flood-fill and defringing:** Edge-seeded BFS alone leaves enclosed background pockets (e.g., between arms) and 1-px anti-aliased rim halos that bleed color during `BOX` downscaling.
- **True line-of-sight visibility prevents texture bleed:** Checking unobstructed visibility all the way to the voxel-grid boundary (instead of only 1 immediate neighbor) keeps front colors (like a red heart) from leaking onto stepped recesses on the back.
