---
name: rendering-shaders-vfx
description: Enforces GPU frame-time budgets, 3D asset/polygon/texture budgets across Mobile, Console/Handheld, and PC, LOD/culling/streaming rules, collision mesh hygiene, draw-call reduction, shader hygiene, and VFX optimization across Unity (URP/HDRP) and Unreal Engine (Lumen/Nanite). Trigger when working on 3D scenes, materials, shaders, lighting, post-processing, 2D overdraw, LODs, or GPU bottlenecks.
---

# Rendering, Shaders, 3D Budgets & VFX Performance

Use this skill whenever designing, reviewing, or optimizing 3D assets, scenes, materials, shaders, lighting, post-processing, 2D overdraw, LODs, VFX, or target-platform GPU budgets.

## Proactive Advisory Triggers

Before writing code or recommending asset settings, **warn the user and propose the right budget/pattern** if the request asks for:
- Importing high-poly hero/environment meshes onto **mobile** with no LOD chain → enforce **LOD0–LOD3 reduction + mobile triangle/bone budgets**.
- Putting `4K` textures on small props or leaving uncompressed `RGBA32` textures → require **texel-density scaling, mipmaps, texture streaming, and platform compression (`ASTC` mobile / `BC7` PC & console)**.
- Enabling real-time shadows on every minor prop/light or running **Lumen/Nanite** blindly on mobile/low-end hardware → enforce **baked/mixed lighting, shadow-caster culling, and target-tier feature gating**.
- Using high-poly `MeshCollider` / `Complex as Simple` collision on moving rigidbodies or props → require **primitive colliders or low-poly convex hulls**.
- Instantiating `renderer.material` per object or duplicating master `UMaterial` assets → require **`sharedMaterial` / GPU Instancing / Material Instances**.

---

## 1. Pipeline & Feature Selection
- **Unity:** Default to **URP (Universal Render Pipeline)** for 2D, stylized 3D, mobile, and cross-platform games. Recommend **HDRP** only for high-end PC/console photorealism.
- **Unreal Engine:** Only enable **Lumen** and **Nanite** when target hardware supports them within the frame budget. For stylized/mobile/high-FPS competitive titles, prefer baked lighting, forward shading, or lightweight LOD chains.

## 2. Draw Calls, Batching & Materials
- **Unity:** Keep shaders **SRP Batcher compatible** (`CBUFFER_START(UnityPerMaterial)`). Use GPU Instancing or `MaterialPropertyBlock` for per-instance variations instead of instantiating new `Material` copies at runtime (`renderer.material` leaks memory and breaks batching; use `sharedMaterial`). *Note: in URP, `MaterialPropertyBlock` breaks SRP Batcher batching—prefer GPU Instancing, vertex attributes, or shared material variants when keeping draw calls SRP-batched.*
- **Unreal:** Always use **Material Instances (`UMaterialInstanceConstant` / `UMaterialInstanceDynamic`)** instead of duplicating master materials. Avoid excessive dynamic material creation in `Tick()`.

## 3. Overdraw & 2D / UI Transparency
- Minimize stacked transparent quads (VFX smoke, layered 2D parallax foliage, full-screen UI overlays).
- Use tight sprite meshes (Polygon/Tight Sprite Mesh in Unity) instead of full-rect quads for large 2D sprites with empty transparent borders.
- Disable `Raycast Target` (Unity uGUI) or set `Hit Test Invisible` (Unreal UMG/CommonUI) on non-interactive visuals.

## 4. Shader & Post-Processing Hygiene
- Avoid dynamic branching (`if/else`) on divergent pixels and unnecessary `discard`/`clip` on mobile tile-based GPUs.
- Keep **Shader Variant** counts under control—never add `multi_compile` keywords globally when `shader_feature` suffices.
- Treat full-screen post-processing (Bloom, SSAO, Motion Blur, Depth of Field) as budgeted passes; provide quality tiers for low-end/mobile targets.

## 5. VFX & Particles
- Cap maximum particle counts, disable unnecessary collision/lights on minor particles, and pool VFX prefabs/Niagara systems instead of spawning/destroying them on every hit.

---

## 6. 3D Asset & Platform Budgets (Mobile / Console / PC)

> Treat these as **starting engineering guardrails**, not rigid universal laws. Real bottlenecks depend on **art style, shader ALU, alpha overdraw, lighting, and target FPS**—always profile on the lowest target device first.

| Budget Metric | Mobile (Mid-Range) | Console / Handheld | PC (Mainstream–High) |
| --- | --- | --- | --- |
| **Target Frame Time** | `33.33 ms` (30 FPS thermal) / `16.67 ms` (60 FPS light) | `16.67 ms` (60 FPS) / `8.33 ms` (120 FPS perf) | `16.67 ms` (60 FPS) / `8.33 ms` (120+ FPS) |
| **Visible Triangles / Frame** *(traditional raster)* | `150K – 500K` | `1M – 4M` | `2M – 8M+` |
| **Hero Character (`LOD0`)** | `5K – 15K` tris | `25K – 80K` tris | `40K – 120K+` tris |
| **Regular Enemy / NPC (`LOD0`)** | `1.5K – 6K` tris | `8K – 25K` tris | `15K – 40K` tris |
| **Small / Repeated Prop (`LOD0`)** | `100 – 800` tris | `500 – 3K` tris | `1K – 6K` tris |
| **Draw Calls / SetPass** | `< 100 – 250` | `1,000 – 2,500` | `1,500 – 4,000` |
| **Skinned Bones (Hero / NPC)** | `≤ 45 – 70` / `≤ 25 – 40` *(2–4 influences)* | `≤ 80 – 150` / `≤ 40 – 80` *(4 influences)* | `≤ 100 – 250` / `≤ 50 – 100` *(4 influences)* |
| **Texture Size (Hero / Prop)** | `1K–2K` / `256–1K` | `2K–4K` / `512–2K` | `2K–4K` / `1K–2K` |
| **Texture Compression** | **`ASTC`** (`4x4` hero/UI, `6x6`/`8x8` world) | **`BC7`** (color/alpha), `BC5` (normal), `BC4` (masks) | **`BC7`** / `DXT1`–`DXT5`, `BC5` (normal), `BC6H` (HDR) |
| **Real-Time Shadow Cascades** | `0 – 1` *(prefer baked / blob shadows)* | `2 – 3` *(distance-culled)* | `3 – 4` *(tunable quality tiers)* |

- **Nanite exception (Unreal 5, PC/current-gen console only):** Static high-poly assets can bypass traditional triangle caps with Nanite, *but* Nanite still does not make masked foliage overdraw, virtual shadow maps, or shader cost free—profile `stat Nanite` / GPU Visualizer.
- **Mobile TBDR & Thermal Headroom:** Tile-based deferred GPUs suffer heavily from alpha-cutout (`clip`/`discard`), high MSAA + post-FX stacks, and overdraw. Target **~70–80% sustained utilization** to prevent thermal throttling after 10–15 minutes of play.
- **Memory & Textures:** Keep **mipmaps enabled** for all 3D world textures (never for crisp UI icons), enable **texture streaming** (`Virtual Texturing` / Unity mip streaming), avoid `4K` maps on small screen-space objects, and enforce consistent **texel density** across each scene.

---

## 7. LOD Chains, Culling, Streaming & 3D Colliders

- **LOD Reduction Baseline:** Author `LOD0` (`100%`) → `LOD1` (`~50%`) → `LOD2` (`~25%`) → `LOD3` (`~10%` or billboard/impostor) → **cull** once screen coverage drops below a few percent. Avoid dense triangles smaller than ~2–4 pixels on screen (quad overshading kills raster throughput).
- **Culling & World Streaming:**
  - **Unity:** Bake **Occlusion Culling** for enclosed/dense static scenes, stream large worlds via **Additive Scenes + Addressables**, and batch foliage/props with GPU Instancing or `BatchRendererGroup`.
  - **Unreal:** Enable **World Partition + HLOD** and Data Layers for open worlds; use distance culling, `UInstancedStaticMeshComponent` (ISM/HISM), and Cull Distance Volumes on props.
- **3D Collision Mesh Hygiene:**
  - Use **primitive colliders** (`Box`, `Sphere`, `Capsule`) or low-poly **convex hulls** for dynamic/moving objects.
  - Avoid non-convex `MeshCollider` / `Complex as Simple` on moving bodies and disable collision completely on purely decorative props/foliage.
  - Put `Cast Shadows = Off` on tiny clutter, ground decals, and distant background meshes.
