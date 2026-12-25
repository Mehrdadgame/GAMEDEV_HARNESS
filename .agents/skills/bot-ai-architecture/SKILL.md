---
name: bot-ai-architecture
description: Design scalable, fair, and performant Bot/NPC AI using the right decision architecture (FSM, Behavior Tree, StateTree, Utility AI, GOAP, ECS/Mass Entity), throttled perception, budgeted pathfinding/avoidance, combat token coordination, and engine-specific routing.
---

# Bot & NPC AI Architecture

Use this skill whenever designing, implementing, or optimizing enemy bots, companion NPCs, stealth guards, squad tactics, ambient wildlife, crowds, or RTS units.

## Companion Skill Routing (Combine When Implementing)
- **Unity bots / 500+ swarms or RTS units:** Also load `.agents/skills/unity-architecture-perf/SKILL.md` (**ECS/DOTS + `ISystem` + `IJobEntity` + Burst** for large counts; **zero-alloc `NonAlloc` physics** for local queries).
- **Unreal bots / large crowds or traffic:** Also load `.agents/skills/unreal-architecture-perf/SKILL.md` (**Mass Entity** for crowds/swarms; **C++** for heavy decision/perception logic; **StateTree** / **Behavior Tree** on `AAIController` for smart hero enemies).

## Proactive Advisory Triggers

Before writing AI code, **warn the user and recommend the proper architecture** if the request asks for:
- One giant `switch`/`if-else` chain inside `Update()` / `Tick()` for multi-phase enemy behavior → recommend **FSM**, **StateTree**, or **Behavior Tree**.
- Spawning hundreds/thousands of `MonoBehaviour` or `ACharacter` bots with individual navmesh/LOS loops → recommend **Unity ECS/DOTS** or **Unreal Mass Entity + Representation LOD**.
- Calling `GameObject.Find`, `FindObjectOfType`, `UGameplayStatics::GetAllActorsOfClass`, or full LOS raycasts **every frame per bot** → recommend **centralized spatial registry + staggered perception timers / `UAIPerceptionComponent`**.
- Recomputing `NavMesh.CalculatePath` / `MoveTo` every single frame → recommend **throttled path invalidation + distance/time thresholds + path caching**.
- Letting every nearby melee bot swing simultaneously with zero telegraphs → recommend **attack tokens / slot budgeting + anticipation telegraphs + reaction delays**.

---

## 1. AI Architecture Decision Matrix

Pick the **simplest** architecture that handles your bot complexity and active count (do not over-engineer a jam enemy with GOAP or a boss with Mass Entity):

| Use Case / Scale | Recommended Pattern | Why |
| --- | --- | --- |
| Simple turrets, traps, 2–4 state patrols/minions | **Finite State Machine (FSM)** | Minimal overhead, crystal-clear transitions, trivial to unit-test as pure code |
| Tactical enemies, stealth guards, companions (5–100 active) | **Behavior Tree** or **Unreal StateTree** | Modular reusable subtrees/states, clear interruption semantics, designer-friendly inspection |
| Dynamic decision-making balancing competing needs (cover vs flank vs heal vs ammo) | **Utility AI** | Smooth score curves avoid brittle priority trees; tunable via data assets (`ScriptableObject` / `UPrimaryDataAsset`) |
| Emergent multi-step planning (survival sims, complex systemic NPCs) | **GOAP** | Flexible chaining of preconditions/effects without hand-authoring every path *(avoid for simple action games)* |
| **Crowds, swarms, hordes, traffic, RTS armies (500+ units)** | **Unity ECS/DOTS** or **Unreal Mass Entity** (+ flow fields / crowd LOD) | Cache-friendly batch updates, Burst/parallel processing, massive tick savings over per-actor AI controllers |

---

## 2. Throttled Perception & Targeting (No Per-Frame World Scans)

- **Central target registry:** Register players/targets once on spawn and remove on destroy (`Subsystem` in Unreal, lightweight registry/event channel in Unity). Never search the scene graph per bot.
- **Distance-first cheap-to-expensive filtering:**
  1. Squared distance check (`sqrMagnitude` / `FVector::DistSquared` — skip `sqrt`).
  2. Field-of-view dot-product cone check.
  3. Only then run an expensive line-of-sight raycast (`Physics.RaycastNonAlloc` / async trace).
- **Stagger updates across frames (AI Tick Bucketing):**
  - Spread N bots across buckets/timers (e.g., evaluate perception at `4–10 Hz` with randomized initial jitter) so all 50 bots never spike on the exact same frame.
  - Lower perception & decision frequency for distant or off-screen bots (**AI LOD**): full tactical AI near player → coarse timer off-screen → statistical/abstract simulation far away.
- **Unreal native preference:** Use **`UAIPerceptionComponent`** (sight/hearing/damage senses with automatic expiration) instead of hand-rolled `Tick()` traces.
- **Memory & hysteresis:** Give bots a brief "last known position" + search timer and hysteresis margins so they don't flicker rapidly between `Alert` and `Idle` at detection edges.

---

## 3. Navigation, Pathfinding & Avoidance Budgets

- **Throttle repathing:** Recalculate paths only when the target moves beyond a threshold (e.g., `> 1.5–2.0 m`), when a path finishes/fails, or on a jittered cooldown (`0.3–1.0 s`)—never every frame.
- **Prefer async / flow-field solutions at scale:** For swarms converging on one goal (tower defense, zombie horde), compute **one shared Flow Field / Dijkstra map** rather than 1,000 individual A* queries.
- **Separate steering from decision:** Decision layer outputs an intent (`MoveTo(pos)`, `Strafe(dir)`, `Attack(target)`); locomotion/avoidance layer (`RVO`, `DetourCrowdManager`, steering forces) resolves local collisions cleanly.
- **Graceful stuck recovery:** Detect minimal displacement over a window while trying to move, then either request an alternate path, hop/side-step, or abort cleanly—never spin in place forever.

---

## 4. Combat Fairness & "Readable" Intelligence

Smart-feeling bots are **readable and fun**, not omniscient aimbots:
- **Combat Token / Slot System:** Cap how many melee/ranged bots can actively commit to high-threat attacks simultaneously (e.g., max `2` melee attackers; others circle, flank, or taunt in outer ring slots). Release tokens cleanly on interrupt, stagger, or death!
- **Reaction delay & human error:** Add tunable reaction latency (`0.2–0.45 s`), aim spread/lead error curves, and sight-break uncertainty instead of instant frame-1 snap-aim.
- **Anticipation telegraphs:** Clear wind-up animation/VFX/audio cue *before* active hit frames so players can dodge, parry, or interrupt.
- **Anti-spam & variety:** Use cooldowns and weighted selection history to prevent bots from repeating the exact same attack 5 times in a row.

---

## 5. Pure Logic Decoupling & Debuggability

- **Keep scoring & transitions unit-testable:** Extract Utility curves, FSM transitions, token acquisition/release, and detection math into plain C#/C++ structs/classes decoupled from `MonoBehaviour`/`AActor` so they run in fast unit tests.
- **Data-driven tuning:** Keep sight range, FOV angles, reaction times, attack weights, and cooldowns in `ScriptableObject` / `UPrimaryDataAsset` / `FMassConstSharedFragment`.
- **Built-in observability:** Expose lightweight debug toggles (Gizmos in Unity `OnDrawGizmosSelected`, Gameplay Debugger category `GLog` / `FVisualLogger` in Unreal) showing current state, active target, last-known position, held combat tokens, and vision cone. Never leave `Debug.Log` spam inside bot loops.

---

## 6. Verification Checklist

Before finishing any Bot/NPC AI task:
- Confirm architecture matches entity count and complexity (FSM/BT/StateTree/Utility vs ECS/Mass Entity).
- Confirm perception uses a target registry + staggered timers + cheap-to-expensive checks (no per-frame `Find*` or `GetAllActorsOfClass`).
- Confirm repathing is throttled and combat tokens/telegraphs are released cleanly on death/interrupt.
- Run `python3 scripts/verify_unity.py` or `python3 scripts/verify_unreal.py` on all modified C#/C++ AI code.
