---
name: rendering-shaders-vfx
description: Enforces GPU frame-time budgets, draw-call reduction, shader hygiene, and VFX optimization across Unity (URP/HDRP) and Unreal Engine (Lumen/Nanite). Trigger when working on materials, shaders, lighting, post-processing, 2D overdraw, or GPU bottlenecks.
---

# Rendering, Shaders & VFX Performance Skill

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
