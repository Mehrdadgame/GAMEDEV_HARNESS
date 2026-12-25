---
name: game-ui-ux
description: Architect accessible, responsive, cross-platform game UI/UX (HUDs, menus, inventories, settings, onboarding) with clean engine routing to Unity UI Toolkit, Unreal CommonUI, and Rive, covering navigation/focus, safe areas, localization, visual hierarchy, and event-driven state binding.
---

# Game UI/UX Architecture & Craft

Use this skill whenever designing, reviewing, or implementing HUDs, menus, inventories, shops, dialogue boxes, settings screens, tooltips, or onboarding flows.

## Companion Skill Routing (Combine When Implementing)
- **Unity UI code:** Also load `.agents/skills/unity-architecture-perf/SKILL.md` (**UI Toolkit** default; avoid legacy uGUI Canvas/World-Space Camera unless diegetic 3D UI is required).
- **Unreal UI code:** Also load `.agents/skills/unreal-architecture-perf/SKILL.md` (**CommonUI** + **Enhanced Input** default; avoid raw UMG stacks and legacy input bindings).
- **Animated vector HUDs, gauges, icons, stylized portraits, or micro-interactions:** Also load `.agents/skills/rive-interactive-ui/SKILL.md` (**Rive** State Machines + View Models instead of heavy sprite sheets or bloated Animator graphs).

## Proactive Advisory Triggers

Before writing UI/UX code or markup, **warn the user and recommend the right pattern** if the request asks for:
- Hardcoded pixel positions/sizes for a single aspect ratio (e.g., 1920×1080 only) → require **responsive flex/anchor layouts + DPI scaling + Safe Area margins**.
- Mouse-only menus with no gamepad/keyboard focus, default focus target, or back-action stack → require **input-agnostic focus routing** (CommonUI / UI Toolkit focus management).
- Hardcoded player-facing text strings in C#/C++ or fixed-width buttons that clip translated text → require **localization keys (`Unity Localization` / Unreal `FText` & String Tables)** and flexible text wrapping/auto-sizing.
- Polling game state every frame inside UI `Update()` / `Tick()` → require **event-driven updates / View Model data binding** (dirty-checked on change).
- Communicating critical state (health, rarities, status effects, team affiliation) **solely by color** → require **shape/icon/pattern/text redundancy** for colorblind safety.
- Cluttered permanent HUD chrome or modal spam during active gameplay → recommend **progressive disclosure / contextual fading**.

---

## 1. Information Hierarchy & Diegetic vs. Overlay Choice

- **Three-tier HUD rule:**
  1. **Critical / glanceable (always or combat-visible):** Health/shield, primary ability cooldown, active threat indicator, objective marker.
  2. **Contextual (fade in on trigger/input):** Interaction prompts, stamina bar (show only while draining/recharging), loot pickup toast, ammo when low.
  3. **Deep inspection (dedicated screen/pause):** Inventory, skill tree, lore, full settings, stats breakdown.
- **Diegetic / World-Space vs. Screen-Space Overlay:**
  - Use **screen-space overlay** (UI Toolkit / CommonUI) for menus, settings, inventories, readable numbers, and critical combat meters where clarity and accessibility matter.
  - Use **diegetic UI** (in-world gauges, weapon ammo counters, subtle enemy posture bars) only when spatial proximity genuinely reduces eye travel and never forces the player to squint during fast motion.

---

## 2. Input-Agnostic Navigation, Focus & Confirmation

- **Screen stack semantics:** Push/pop menus explicitly (`Gameplay` → `Pause` → `Settings` → `ConfirmModal`); Back/Cancel (`Esc` / `B` / `Circle`) always pops the top layer and restores focus to the exact button that opened it.
- **Initial focus guarantee:** Every opened screen must immediately focus a deterministic primary control when gamepad/keyboard navigation is active—never leave focus lost on a dead background node.
- **Dynamic input glyph swapping:** Bind prompts (`[E] Interact` / `[X] Interact`) to active input device actions (Enhanced Input / Unity Input System), never hardcoded key labels.
- **No accidental destructive actions:** Require hold-to-confirm or a secondary confirmation modal for irreversible actions (delete save, quit without saving, reset bindings).
- **Touch targets & click padding:** Minimum interactive hit area ~`44–48 dp` on mobile/handheld screens (Steam Deck, Switch, phones) even when the visual icon is smaller.

---

## 3. Responsive Layout, Safe Areas & Accessibility

- **Safe Areas & Ultrawide:** Anchor critical HUD corners inside platform/TV **Safe Area** insets (mobile notches, home indicators, console overscan). Cap maximum menu content width and center cleanly on 21:9/32:9 monitors while allowing background art to bleed edge-to-edge.
- **Localization-ready layouts:** Reserve **~30–40% horizontal expansion room** for languages like German, Russian, or French; support RTL mirroring when Arabic/Persian/Hebrew are targeted; use dynamic localized fonts with fallback glyphs.
- **Readability & Accessibility baselines:**
  - Maintain strong contrast (target **≥ 4.5:1** for body copy, **≥ 3:1** for large headers/HUD icons); place subtle dark scrims or thin outlines behind floating world-space text.
  - Never encode meaning with color alone—pair rarity/team/warning states with distinct **icons, silhouettes, borders, or labels**.
  - Expose UI scale, subtitle background/size, screen-shake toggle, and colorblind palette options in Settings from day one.

---

## 4. State Binding & Performance Hygiene

- **Zero UI logic in simulation; zero simulation logic in UI:** UI reads immutable snapshots/View Models and dispatches semantic commands (`RequestEquipItem(itemId)`, `RequestPause()`)—it never mutates gameplay HP/inventory arrays directly.
- **Push-on-change updates:** Subscribe to state-changed events in `OnEnable` / `NativeConstruct` and **unsubscribe symmetrically** in `OnDisable` / `NativeDestruct`. Never call `root.Q<>()` or format strings (`$"{hp}/{maxHp}"`) every frame.
- **Virtualize long lists:** Use `ListView` (UI Toolkit) or `UListView` / `UTileView` (CommonUI/UMG) for inventories, leaderboards, or server browsers with 50+ items instead of instantiating every row up front.
- **Debounce noisy feedback:** Gate rapid hits/pickups so HUD popups coalesce or pool cleanly via `ObjectPool<T>` / widget pools rather than spawning hundreds of overlapping elements.

---

## 5. Verification Checklist

Before finishing any UI/UX task:
- Confirm layout uses responsive flex/anchors, Safe Area awareness, and localization keys (no hardcoded UI strings).
- Confirm gamepad/keyboard focus, back-navigation stack, and device-aware prompt glyphs are accounted for.
- Confirm UI updates are event-driven/data-bound (no per-frame polling or string allocations).
- Confirm accessibility basics (contrast + non-color redundancy + touch/click hit targets).
- Run `python3 scripts/verify_unity.py` or `python3 scripts/verify_unreal.py` on all modified C#/C++ UI scripts.
