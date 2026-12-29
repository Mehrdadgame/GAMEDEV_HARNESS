---
name: unity-architecture-perf
description: Enforce senior-level Unity architecture and performance standards including UI Toolkit over legacy uGUI Canvas, ECS/DOTS decision matrix (ISystem, IJobEntity, Burst), zero-allocation hot paths, NonAlloc physics, ObjectPool, and Addressables.
---

# Unity Architecture & Performance

Use this skill whenever designing, reviewing, or writing Unity C# systems, UI, spawning, physics, or simulation code.

## Proactive Advisory Triggers

Before writing code, **warn the user and recommend the modern alternative** if the request asks for:
- Legacy uGUI `Canvas` / World-Space `Camera` UI for standard HUDs, menus, inventories, or settings → recommend **UI Toolkit (UXML + USS + C# Data Binding)**.
- Hundreds or thousands of `MonoBehaviour` instances with individual `Update()` loops → recommend **Unity ECS / DOTS** (or the **Hybrid Pattern**).
- `GetComponent`, `FindObjectOfType`, `GameObject.Find`, `Camera.main`, LINQ, or string concatenation inside `Update` / `FixedUpdate` / `LateUpdate` → require **cached references** and **zero-alloc** code.
- `Instantiate` / `Destroy` loops for projectiles, VFX, or enemies → recommend **`UnityEngine.Pool.ObjectPool<T>`**.
- `Resources.Load()` → recommend **Addressables** (`Addressables.LoadAssetAsync<T>` / `AssetReferenceT<T>`).
- Legacy `UnityEngine.Input` (`Input.GetKey`, `Input.GetAxis`, `Input.GetButtonDown`) → recommend the **Unity Input System** (`InputActionAsset`, `InputActionReference`, callbacks, control schemes, and rebinding).

---

## 1. UI Architecture: Default to UI Toolkit

- **Default choice:** Use **UI Toolkit (`UXML` + `USS` + C# Data Binding)** for HUDs, menus, inventories, modals, tooltips, and responsive cross-resolution interfaces.
- **Why avoid legacy uGUI `Canvas` and World-Space `Camera` UI for standard overlays:**
  - Changing a single element dirties its entire `Canvas`, triggering expensive mesh/batch rebuilds.
  - Nested layout groups cascade layout recalculations on every resize or text change.
  - High overdraw from transparent stacked panels and tight coupling between layout and MonoBehaviour scripts.
  - UI Toolkit uses a retained Flexbox-like layout engine (Yoga), GPU-friendly batching, reusable stylesheets (`USS`), and clean data separation.
- **When legacy uGUI / World-Space Canvas is acceptable:**
  - Explicitly required **diegetic 3D UI** (e.g., an in-world terminal screen or curved VR panel mapped directly onto world geometry) where UI Toolkit world-space panels do not fit project requirements.
  - Hard dependency on a legacy third-party uGUI asset.
- **Data Binding Hygiene:**
  - Bind runtime C# state objects to UI Toolkit controls via Unity's Runtime Data Binding (`dataSource`, `CreateProperty` / `INotifyBindablePropertyChanged`) or cache queried `VisualElement` handles once in `OnEnable()` (`root.Q<Label>("health-label")`).
  - Never call `root.Q<>()` or rebuild class lists / strings every frame; push updates only when values actually change.
  - Consider **Rive** (see `.agents/skills/rive-interactive-ui/SKILL.md`) for heavily animated stylized vector HUD gauges, icons, or character portraits.

---

## 2. ECS / DOTS Decision Matrix

Choose the simplest architecture that meets the entity and frame-budget requirements:

| Approach | When to Use | Why |
| --- | --- | --- |
| **Unity ECS / DOTS** (`Unity.Entities`, `Burst`, `Job System`) | **500+ active units**, bullet-hell projectiles, crowds, RTS/colony sims, heavy AI/steering, dense physics or spatial queries | Contiguous archetype chunk layout (cache locality), SIMD via Burst, lock-free multi-threading across CPU cores, near-zero GC pressure |
| **`MonoBehaviour`** | Unique hero/player controllers, complex narrative/cutscene orchestration, small-scale prototypes, editor tools, third-party SDK glue | Fast iteration, mature tooling, direct animator/scene/inspector workflows with negligible overhead at low instance counts |
| **Hybrid Pattern** | Medium-to-large simulations that still need rich hero visuals, VFX Graph, or UI Toolkit HUDs | Run simulation, movement, and targeting in **ECS + Burst Jobs**; sync snapshots/events to lightweight `MonoBehaviour` / UI Toolkit bridges strictly for presentation |

### Mandatory ECS / DOTS Rules
- **Enforce `ISystem` (unmanaged struct) over `SystemBase` (managed class):** `ISystem` supports `[BurstCompile]` on both the struct and lifecycle methods (`OnCreate`, `OnUpdate`, `OnDestroy`), eliminating managed overhead and enabling full native code generation.
- **Use `IJobEntity` for parallel iteration:** Prefer `[BurstCompile] partial struct MoveJob : IJobEntity` scheduled via `ScheduleParallel()` over main-thread `foreach` queries when work scales with entity count.
- **Defer structural changes:** Never add/remove components or create/destroy entities inside parallel jobs. Record into an `EntityCommandBuffer.ParallelWriter` (e.g., via `BeginSimulationEntityCommandBufferSystem.Singleton`) and play back at sync points.
- **Keep `IComponentData` unmanaged:** Store blittable structs, `Entity`, `float3`, `FixedString64Bytes`, or `BlobAssetReference<T>`—avoid managed classes, strings, or `List<T>` inside hot-path components.

```csharp
// GOOD: Unmanaged, Burst-compiled ISystem + parallel IJobEntity
[BurstCompile]
public partial struct ProjectileMoveSystem : ISystem
{
    [BurstCompile]
    public void OnUpdate(ref SystemState state)
    {
        float dt = SystemAPI.Time.DeltaTime;
        new MoveJob { DeltaTime = dt }.ScheduleParallel();
    }

    [BurstCompile]
    public partial struct MoveJob : IJobEntity
    {
        public float DeltaTime;

        private void Execute(ref LocalTransform transform, in ProjectileVelocity velocity)
        {
            transform.Position += velocity.Value * DeltaTime;
        }
    }
}
```

---

## 3. Zero-Allocation Hot Paths (`Update` / `FixedUpdate` / `LateUpdate`)

Managed allocations in per-frame loops trigger Boehm GC stop-the-world spikes that break 60/120 FPS frame pacing.

### Strictly Banned Inside `Update`, `FixedUpdate`, and `LateUpdate`
- `GetComponent<T>()`, `GetComponents<T>()`, `GetComponentInChildren<T>()`, `GetComponentInParent<T>()` (including string/typeof overloads)
- `GameObject.Find(...)`, `GameObject.FindWithTag(...)`, `GameObject.FindGameObjectsWithTag(...)`
- `FindObjectOfType<T>()`, `FindObjectsOfType<T>()` (and `FindFirstObjectByType` / `FindObjectsByType` in loops)
- `Camera.main` (cache in `Awake()`/`Start()` or listen for camera-switch events)
- **LINQ** (`.Where(`, `.Select(`, `.SelectMany(`, `.ToList(`, `.ToArray(`, `.OrderBy(`, `.GroupBy(`, `.Distinct(`, `.Any(`, `.FirstOrDefault(`, etc.) — allocates enumerators, delegates, closures, and collections
- String concatenation (`+`), interpolation (`$""`), or `string.Format`/`Concat` for UI/debug output every frame
- `.tag ==` / `.tag !=` (allocates a string copy every call; use `CompareTag()` or `LayerMask`)
- Boxing value types, capturing closures inside lambdas, or allocating `new T[]` / `new List<T>()` / `new StringBuilder()` per frame
- `yield return new WaitForSeconds(...)` in repeating coroutines (cache instances in fields) and `renderer.material` (clones the material and breaks batching; use `sharedMaterial`, GPU Instancing, or `MaterialPropertyBlock`)

> *Stack vs. heap nuance:* Declaring local value types inside `Update()` (e.g., `float dt = Time.deltaTime;`, `int i = 0;`, `Vector3 dir = ...;`) lives on the stack/registers and causes **zero** GC pressure—never avoid clean value-type locals. Target **heap allocations** and expensive lookups instead.

### Required Physics Pattern: `NonAlloc` Queries
Pre-allocate fixed-size hit/collider arrays as fields and reuse them every frame:

```csharp
// BAD: Per-frame lookup, allocation, and LINQ inside Update
private void Update()
{
    var rb = GetComponent<Rigidbody2D>();
    var mainCam = Camera.main;
    var nearby = Physics.OverlapSphere(transform.position, 5f)
        .Where(c => c.enabled)
        .ToList();
}

// GOOD: Cached references + pre-allocated NonAlloc buffer
private Rigidbody2D _rb;
private Camera _mainCam;
private readonly Collider[] _overlapBuffer = new Collider[16];

private void Awake()
{
    _rb = GetComponent<Rigidbody2D>();
    _mainCam = Camera.main;
}

private void FixedUpdate()
{
    int count = Physics.OverlapSphereNonAlloc(transform.position, 5f, _overlapBuffer, _targetMask);
    for (int i = 0; i < count; i++)
    {
        ProcessHit(_overlapBuffer[i]);
    }
}
```

Use `Physics2D.RaycastNonAlloc`, `Physics2D.OverlapBoxNonAlloc`, `Physics2D.BoxCastNonAlloc`, and `Physics.OverlapSphereNonAlloc` / `Physics.RaycastNonAlloc` with explicit `LayerMask`s. Size buffers thoughtfully and monitor truncation if `count == buffer.Length`.

---

## 4. Memory & Asset Management

### Object Pooling (`UnityEngine.Pool.ObjectPool<T>`)
Use `ObjectPool<T>` for **all** frequently spawned objects (projectiles, hit VFX, damage popups, enemies, transient audio emitters):

```csharp
private ObjectPool<Projectile> _pool;

private void Awake()
{
    _pool = new ObjectPool<Projectile>(
        createFunc: () => Instantiate(_prefab),
        actionOnGet: p => p.OnSpawned(),
        actionOnRelease: p => p.OnDespawned(),
        actionOnDestroy: p => Destroy(p.gameObject),
        collectionCheck: true, // Guard against double-release in dev builds
        defaultCapacity: 32,
        maxSize: 256
    );
}
```

Always reset velocity, timers, trails, and event hooks inside `actionOnGet` / `actionOnRelease` so pooled objects never leak stale state.

### Addressables Over `Resources.Load()`
- **Avoid `Resources.Load()`:** Everything placed under `Resources/` bloats the startup index, increases build load time and peak memory, and forces synchronous main-thread loading that stalls frames.
- **Use Addressables:** Reference assets via `AssetReferenceT<T>` (or string keys wrapped in typed constants) and load asynchronously with `Addressables.LoadAssetAsync<T>()`.
- **Release symmetrically:** Store the `AsyncOperationHandle<T>` and call `Addressables.Release(handle)` when the owner unloads or transitions scenes to prevent GPU/RAM leaks.

---

## 5. Input Architecture: Unity Input System

- **Default choice:** Use the **Unity Input System** package (`UnityEngine.InputSystem`) with `InputActionAsset` / `InputActionReference`, action maps (`Gameplay`, `UI`), control schemes (Keyboard/Mouse, Gamepad, Touch), and built-in rebinding APIs.
- **Avoid legacy `UnityEngine.Input` polling** (`Input.GetAxisRaw`, `Input.GetKeyDown`, `Input.GetButtonDown`) for production projects: it lacks multi-device hot-swapping, deadzone/processor pipelines, action-map gating, and clean runtime rebinding.
- **Subscription hygiene:**
  - Always bind named handler methods (`started`, `performed`, `canceled`) in `OnEnable()` and **unsubscribe symmetrically** in `OnDisable()`—never subscribe with anonymous lambdas you cannot unsubscribe.
  - Enable/disable at the action-map owner level (e.g., `PlayerInput` or a dedicated input reader) so disabling one consumer never kills a shared action asset used by other systems.
  - Latch discrete presses inside callbacks and consume them in `FixedUpdate()` for physics-driven gameplay.

---

## 6. Verification Checklist

Before finishing any Unity C# task, run:

```bash
python3 scripts/verify_unity.py <path-to-cs-dir>
```

Confirm:
- Exit code is `0` (zero hot-path errors).
- Any `Resources.Load` warnings are replaced with Addressables (or explicitly flagged as a temporary legacy exception).
- All frequent spawns use `ObjectPool<T>` and all UI defaults to UI Toolkit unless diegetic 3D UI was explicitly requested.
