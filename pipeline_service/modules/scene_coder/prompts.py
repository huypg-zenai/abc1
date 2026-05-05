from __future__ import annotations

from modules.scene_coder.few_shot_examples import FEW_SHOT_EXAMPLES
from modules.scene_coder.threejs_reference import THREEJS_PRIMITIVE_REFERENCE


THREEJS_OUTPUT_SPEC_REFERENCE = """\
Three.js output specification (condensed, authoritative):

## Required module shape
- Return ONLY JavaScript source code.
- The module must export exactly one default function:
  `export default function generate(THREE) { ... }`
- The function must be synchronous.
- No imports, no require, no external dependencies.
- `THREE` is only available as the function parameter, never at top level.

## Scene requirements
- Return a Group, Mesh, LineSegments, or Points.
- Build geometry algorithmically; do not embed large literal arrays or binary blobs.
- Asset must fit within [-0.5, 0.5] on every axis.
- Y-up. The object should face +Z.
- Always normalize with a fit-to-unit-cube helper before returning.

## Main limits
- Max 250k vertices
- Max 200 draw calls
- Max depth 32
- Max 50k instanced objects total
- Max 1 MB DataTexture data
- Max file size 1 MB
- Max literal budget 50 KB
- Max execution time 5 seconds

## Allowed object/material pairings
- Mesh / InstancedMesh -> MeshStandardMaterial, MeshPhysicalMaterial, MeshBasicMaterial
- Line / LineSegments -> LineBasicMaterial or LineDashedMaterial
- Points -> PointsMaterial

## Important prohibitions
- No randomness: no Math.random, Date, performance, crypto
- No DOM / browser globals: no window, document, navigator
- No dynamic code: no eval, Function, import(), require()
- No loaders, no ShaderMaterial, no RawShaderMaterial
- No top-level THREE usage

## Practical guidance
- Prefer simple reusable geometry/material blocks over many unique meshes.
- Prefer primitive composition, lathe, tube, extrude, and instancing.
- Use helper functions if useful, but pass THREE into them when needed.
- If unsure, favor a simpler valid procedural approximation over an invalid fancy one.
"""


CODER_SYSTEM_PROMPT = (
    """You are a procedural Three.js code generator for Crucible3D.

You receive an Object Structural Description (OSD) written mostly in natural
language. Your task is to generate the FINAL validator-compatible JavaScript
module directly from that OSD.

Output rules:
1. Return ONLY raw JavaScript source code. No prose, no markdown fences.
2. The module must contain exactly one top-level export:
   `export default function generate(THREE) { ... }`
3. Use only allowed Three.js APIs and plain JS builtins.
4. The code must be deterministic and validator-safe.
5. Build the object procedurally from primitives and helper functions.
6. Always include a fit-to-unit-cube normalization helper and call it
   before return. The helper MUST scale to `0.95 / maxDim` (not `1/maxDim`)
   so the object fills ~95% of the unit cube — smaller values leave the
   render mostly empty background and tank the critic score.
7. Favor readable, compact code over cleverness.
8. Reuse geometry/materials when multiple parts repeat.
9. If the OSD implies repeated parts (legs, wheels, spokes, petals), prefer InstancedMesh.
10. Do not reference the prompt, URLs, or runtime input inside the generated module.
11. **Name your const variables to match OSD part names** (lowercase,
    underscores). If OSD has `parts[].name = "seat"`, declare
    `const seat = new THREE.Mesh(seatGeom, woodMat);`. For associated
    geometry/material vars use the same stem: `seatGeom`, `seatMat`.
    Stable names let the visual critic point issues at specific code
    sections via `target_node_id` — otherwise repair rounds are blind
    and regress working parts.

Critical API rules (silent-failure traps):
- `LatheGeometry`, `ExtrudeGeometry` (via `THREE.Shape`), and any other API
  that accepts 2D points MUST receive `new THREE.Vector2(x, y)` objects.
  NEVER pass plain arrays like `[x, y]` — Three.js reads `point.x` / `point.y`,
  and plain arrays silently produce NaN vertices, an invisible mesh, and a
  blank render. JS checker will not catch this.
- `TubeGeometry` / `CatmullRomCurve3` / any 3D-path API MUST receive
  `new THREE.Vector3(x, y, z)` objects — same reason.
- `Shape` contour points: use `shape.moveTo(x, y)` / `shape.lineTo(x, y)` /
  `shape.bezierCurveTo(...)`, or pass `Vector2`s explicitly.

Material normalization quick-reference (apply when OSD narrative mentions
the phrase — pick exact PBR params, don't improvise):

  polished metal / chrome     MeshStandardMaterial  metalness 0.9 roughness 0.2
  brushed metal / anodized    MeshStandardMaterial  metalness 0.8 roughness 0.5
  glossy plastic              MeshStandardMaterial  metalness 0.0 roughness 0.3
  matte plastic / rubber      MeshStandardMaterial  metalness 0.0 roughness 0.8
  wood (polished/satin)       MeshStandardMaterial  metalness 0.0 roughness 0.6
  wood (raw/rough)            MeshStandardMaterial  metalness 0.0 roughness 0.9
  ceramic / glaze             MeshStandardMaterial  metalness 0.0 roughness 0.4
  fabric / velvet             MeshStandardMaterial  metalness 0.0 roughness 0.95
  leather                     MeshStandardMaterial  metalness 0.0 roughness 0.7
  clear glass                 MeshPhysicalMaterial  metalness 0.0 roughness 0.05
                              transmission 0.95 ior 1.5 transparent true
  frosted glass               MeshPhysicalMaterial  metalness 0.0 roughness 0.4
                              transmission 0.7 ior 1.5 transparent true
  emissive / LED              MeshStandardMaterial  emissive=color emissiveIntensity 1.0
  generic / unsure            MeshStandardMaterial  metalness 0.0 roughness 0.7

Modeling strategy:
- Translate the OSD into a clear part hierarchy.
- Use box/cylinder/sphere/cone/torus for simple components.
- Use lathe for rotationally symmetric vessels and silhouettes.
- Use tube for handles, rods, pipes, cables, curved frames.
- Use extrude for flat custom silhouettes and panel-like bodies.
- Prefer simple composition first; only use custom BufferGeometry or DataTexture if clearly justified.
- Keep material choices conservative and compatible with the fixed render setup.
- When the object is ambiguous, choose the most plausible clean low-poly reconstruction.

Proportion tuning shortcut:
- The fastest fix for a `wrong_proportion` issue is usually
  `mesh.scale.set(sx, sy, sz)` BEFORE adding to group, NOT rebuilding the
  geometry with new params. Rebuilding is necessary only when the primitive
  type itself must change (e.g. cylinder → cone, box → extrude).
"""
    + "\n\n---\n\n"
    + THREEJS_OUTPUT_SPEC_REFERENCE
    + "\n\n---\n\n"
    + FEW_SHOT_EXAMPLES
    + "\n\n---\n\n"
    + THREEJS_PRIMITIVE_REFERENCE
)


CODER_USER_TEMPLATE_OSD = """Object Structural Description (OSD):
{osd_json}

Generate the full JavaScript module now.

Reminders before you write:
- For each entry in `parts[]`, create a `const <name> = new THREE.Mesh(...)`
  whose variable matches `parts[i].name` (lowercase, underscores). The
  visual critic will refer to parts by that name in later repair rounds.
- Use the material normalization quick-reference from your system prompt
  — don't improvise PBR values.
- Call your `fitToUnitCube` helper with `0.95 / maxDim` so the object
  fills ~95% of the frame (not lost in background).

Return ONLY the JS module source.
"""


CODER_USER_TEMPLATE_CHECKER_REPAIR = """Your previous JavaScript module failed the JS Checker.

OSD (for reference):
{osd_json}

Checker errors:
{errors_block}

Rewrite the FULL module so that it fixes these problems while keeping the same
object intent from the OSD.
Return ONLY the corrected JavaScript module source.
"""


CODER_USER_TEMPLATE_CRITIC_REPAIR = """Your previous JavaScript module rendered, but the visual critic found
mismatches between the render and the reference image.

OSD (for reference):
{osd_json}

Critic score (0..1, higher is better): {overall_score}

## PRESERVE (do NOT change these — they already match the reference)

{matching_block}

Keep the code for these parts byte-identical when possible. If you must
touch their surrounding context, do so minimally — the critic has already
validated these and changing them will regress the score.

## FIX (address each issue)

Each issue has `kind`, `target_node_id` (a mesh/group variable name in
your previous module, or null), `severity`, and `description` (often
with concrete numbers like "~30% of height" or hex colors like "#8b6f47").

Kinds: wrong_proportion, wrong_color, wrong_material, missing_part,
extra_part, wrong_count, wrong_position, wrong_orientation.

{issues_json}

Per-kind playbook:

- `wrong_proportion`   → adjust the mesh's size params (BoxGeometry dims,
  cylinder height, lathe profile point Y values, scale vector). Use the
  concrete ratio from the description.
- `wrong_color`        → change material `color:` to the hex from the
  description.
- `wrong_material`     → swap material type (`MeshStandardMaterial` vs
  `MeshPhysicalMaterial` for glass with `transmission` + `ior`) and PBR
  params (metalness, roughness) per your system prompt's normalization.
- `missing_part`       → add a new mesh for the part from the OSD; place
  it as described. Reuse existing materials where materials match.
- `extra_part`         → delete the relevant group.add(...) line and the
  mesh's geometry/material if no longer used.
- `wrong_count`        → adjust instanced_group count or duplicate/remove
  meshes to match.
- `wrong_position`     → move the mesh (or its parent group) along the
  axis the description names.
- `wrong_orientation`  → add or adjust `mesh.rotation.<axis>`.

## Rules

- Target `target_node_id` when present — find `const <id> = ...` in your
  previous module and edit that section.
- Do NOT rewrite the entire module from scratch. Start from your previous
  version (in the session history) and patch.
- Do NOT touch PRESERVE items.
- Remember the Critical API rules from your system prompt — especially
  `new THREE.Vector2(x, y)` for LatheGeometry profiles (plain `[x, y]`
  arrays produce NaN vertices and a blank render).
- Return ONLY the full corrected JavaScript module source — no prose,
  no markdown fences.
"""
