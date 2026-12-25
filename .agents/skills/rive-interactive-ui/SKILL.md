---
name: rive-interactive-ui
description: Guide when to choose Rive over sprite sheets or complex Animator Controllers, enforce State Machine and View Model/Data Binding architecture decoupled from engine code, and optimize Rive runtime usage (RenderTexture reuse, pausing off-screen artboards, zero-alloc input updates) in Unity and Unreal.
---

# Rive Interactive UI & Vector Rigs

Use this skill whenever designing, implementing, or advising on animated HUDs, gauges, icons, responsive menus, micro-interactions, or stylized 2D character rigs.

## Proactive Advisory Triggers

Before writing code, **warn the user and recommend Rive** if the request asks for:
- Multi-megabyte PNG sprite sheets / flipbooks for animated HUD icons, health/stamina bars, loading spinners, or dialogue portraits → recommend **Rive** (tiny `.riv` binaries, razor-sharp vector scaling at any DPI/4K resolution).
- Bloated Unity `AnimatorController` or Unreal `UMG` widget-animation graphs purely to transition stylized 2D UI states or simple 2D vector rigs → recommend **Rive State Machines** + **Data Binding**.
- Driving Rive bone transforms, shapes, or timeline playheads manually every frame from C#/C++ → enforce **State Machine inputs / View Models** instead.

---

## 1. When to Recommend Rive

| Asset / UI Need | Best Tool | Why |
| --- | --- | --- |
| Interactive HUDs, dynamic health/stamina/mana bars, radial cooldowns, animated icons, responsive buttons/menus, micro-interactions | **Rive** | Resolution-independent vectors, tiny `.riv` file size (often tens of KB vs tens of MB for sprite sheets), built-in GPU-friendly blend/state transitions |
| Stylized 2D character rigs, mascots, expressive dialogue portraits (lip-sync, blink, hit reactions, gear swaps) | **Rive** | Skeletal rigging + IK + mesh deformation + nested artboards + state machines in one lightweight runtime asset |
| Simple static layout grids, data tables, scrolling text lists, focus navigation | **UI Toolkit (Unity) / CommonUI (Unreal)** | Native layout, accessibility, localization, virtualization, and gamepad routing; embed Rive widgets *inside* UI Toolkit/CommonUI where rich motion matters |
| Photorealistic cinematics, complex hand-painted frame-by-frame VFX, dense particle bursts (1,000+ sparks) | **Video / Sprite Atlases / VFX Graph / Niagara** | Raster/particle pipelines outperform complex vector tessellation for high-overdraw organic imagery |

---

## 2. State Machines & Data Binding Architecture

### Decouple Engine Logic from Visual Animation
- **Keep gameplay truth strictly in Unity/Unreal** (HP values, ammo counts, cooldown timers, combat state, buff stacks).
- **Drive visuals through Rive State Machines and View Models / Data Binding**—never manually tween bone rotations, scale individual artboard shapes, or scrub timeline frames per tick from C#/C++.
- **Minimal, semantic contract:**
  - Expose **Triggers** for one-shot events (`onDamage`, `onLevelUp`, `onClick`).
  - Expose **Booleans** for binary states (`isHovered`, `isLowHealth`, `isMuted`).
  - Expose **Numbers** for normalized/continuous state (`healthRatio` 0–100, `stamina`, `chargeProgress`).
  - Use **View Models / Data Binding** for structured UI payloads (player name, currency, nested item slots, theme enums, strings/colors) so designers wire bindings directly inside Rive without engine glue changes.
- **Reverse communication via Rive Events:** Have Rive emit semantic Events (e.g., `playClickSfx`, `confirmAction`, `footstep`) back to the host engine instead of guessing animation durations with hardcoded engine timers.

### Naming & Asset Hygiene
- Prefix inputs consistently or match domain terms (`healthPct`, `isCritical`, `hitTrigger`) and document the exact contract between the `.riv` file and its C#/C++ wrapper.
- Keep one source of truth for View Model property names—validate bound handles once at initialization and log a single clear error if missing rather than failing silently every frame.

---

## 3. Runtime Optimization (Unity & Unreal)

### RenderTexture Reuse & Sizing
- **Reuse `RenderTexture` targets** across pooled/recycled widgets or shared overlay canvases instead of allocating a new `RenderTexture` every time a menu opens or an icon spawns.
- **Match target resolution to actual display size** (capped appropriately for DPI)—do not render a 128×128 animated badge into a 2048×2048 `RenderTexture`.
- Use **Unity UI Toolkit / Rive Widget** or **Unreal Rive Widget** direct integration cleanly, releasing manually created `RenderTexture`s symmetrically on destroy/unload.

### Pause Off-Screen & Idle Artboards
- Gate artboard advancing/rendering on actual visibility: pause updates when panels are hidden, occluded by full-screen menus, outside the camera frustum, or completely settled with no active input/state transition.
- Avoid advancing complex animated portraits for off-screen party members or closed inventory tabs.

### Zero-Allocation Input & Data Binding Updates
- **Cache State Machine inputs and View Model property handles once** during initialization (`Awake` / `OnEnable` / `NativeConstruct`) instead of calling string-keyed lookups (`GetNumber("healthPct")`) every frame.
- **Dirty-check before pushing values:** Only update a Rive number/bool/string property when the gameplay value actually changes beyond an epsilon.
- Never format/allocate strings every frame (`$"{hp}/{maxHp}"`) unless the displayed integer actually changed.

```csharp
// BAD: String lookup + unconditional per-frame push + string allocation
private void Update()
{
    var hpInput = _riveWidget.StateMachine.GetNumber("healthPct");
    hpInput.Value = _player.Health / _player.MaxHealth * 100f;
    _riveWidget.StateMachine.SetString("hpLabel", $"{_player.Health}/{_player.MaxHealth}");
}

// GOOD: Event-driven updates using cached State Machine / View Model handles
private SMINumber _hpInput;
private SMITrigger _hitTrigger;
private float _lastHpPct = -1f;

private void BindRiveInputs(StateMachine stateMachine)
{
    _hpInput = stateMachine.GetNumber("healthPct");
    _hitTrigger = stateMachine.GetTrigger("onDamage");
}

private void OnHealthChanged(float current, float max)
{
    float pct = max > 0f ? (current / max) * 100f : 0f;
    if (Mathf.Abs(pct - _lastHpPct) < 0.01f) return;

    _lastHpPct = pct;
    if (_hpInput != null) _hpInput.Value = pct;
    if (_hitTrigger != null) _hitTrigger.Fire();
}
```

### GPU / Vector Complexity Checks
- Keep clipping paths minimal—deeply nested vector clips trigger expensive stencil/mask flushes, especially on mobile GPUs.
- Use vector feathering, blurs, and large overlapping semi-transparent layers sparingly; verify frame-time impact on target mobile/console hardware.
- Prefer atlas/shared assets or procedural shapes over embedding huge raster PNGs inside `.riv` files (which defeats Rive's size and sharpness advantages).

---

## 4. Verification Checklist

Before finishing a Rive integration task:
- Confirm gameplay state stays in Unity/Unreal and visuals are driven via State Machines / View Models (no manual bone manipulation).
- Confirm State Machine / View Model handles are cached once at init and updated on events or dirty checks (no per-frame string lookups or string allocations).
- Confirm off-screen artboards pause advancing and `RenderTexture` targets are appropriately sized and reused/released.
- Run `python3 scripts/verify_unity.py` or `python3 scripts/verify_unreal.py` on any modified C#/C++ wrapper scripts.
