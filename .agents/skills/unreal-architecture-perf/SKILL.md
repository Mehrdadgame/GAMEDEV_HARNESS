---
name: unreal-architecture-perf
description: Enforce senior-level Unreal Engine architecture and performance standards including C++ vs Blueprint boundaries, Tick elimination, Mass Entity (ECS), CommonUI, Enhanced Input, Gameplay Ability System (GAS), Material Instances, and TSoftObjectPtr async loading.
---

# Unreal Engine Architecture & Performance

Use this skill whenever designing, reviewing, or writing Unreal Engine C++ (`.h` / `.cpp`), Blueprint architecture, AI/crowd systems, UI, input, combat, or rendering setup.

## Proactive Advisory Triggers

Before writing code, **warn the user and recommend the modern alternative** if the request asks for:
- Core gameplay loops, heavy math, replication/networking, or Tick-heavy logic in **Blueprints** → recommend **C++** (exposing clean `UPROPERTY`/`UFUNCTION` hooks to BP).
- Enabling `bCanEverTick = true` for polling state or periodic checks → recommend **Timers (`FTimerHandle`)**, **Delegates**, or **event-driven updates**.
- Hundreds or thousands of `ACharacter` / `AActor` instances for crowds, traffic, swarms, or ambient AI → recommend **Mass Entity (`FMassFragment`, `FMassProcessor`, `FMassEntityQuery`)**.
- Raw UMG widgets for multi-platform menus or legacy Axis/Action input mappings → recommend **CommonUI** and **Enhanced Input System**.
- Ad-hoc combat/cooldown/buff spaghetti inside Player/Character classes → recommend **Gameplay Ability System (GAS)**.
- Duplicating base `UMaterial` assets for minor tweaks → recommend **Material Instances**.
- Hard `UPROPERTY` asset references to heavy meshes/textures or synchronous `LoadObject` calls → recommend **`TSoftObjectPtr<T>`** + async loading.

---

## 1. C++ vs Blueprints Architecture

| Responsibility | Where It Lives | Rationale |
| --- | --- | --- |
| Core gameplay loops, state machines, heavy math/vectors, pathfinding glue, networking/replication, serialization, Tick-heavy systems | **C++** | Native execution speed (~10x+ faster than BP VM on tight loops), strict typing, diffable code review, cleaner memory/GC control |
| High-level level orchestration, visual/timing tweaking, Animation Blueprints, UI layout styling, designer-facing configs (`UPrimaryDataAsset`) | **Blueprints** | Rapid artist/designer iteration without recompiles; minimal per-frame VM cost when event-driven |

### Tick Elimination Policy
- Default to `PrimaryActorTick.bCanEverTick = false;` (and `PrimaryComponentTick.bCanEverTick = false;`) in constructors.
- Replace polling in `Tick()` with:
  - **Timers:** `GetWorldTimerManager().SetTimer(TimerHandle, this, &AMyActor::RefreshState, 0.25f, true);`
  - **Delegates / Events:** React to overlap, attribute change, input, or replication (`OnRep_*`) callbacks.
  - **Tick throttling / gating:** If `Tick()` is genuinely unavoidable (e.g., custom per-frame procedural spring/camera interpolation), set `TickInterval`, toggle `SetActorTickEnabled(false)` whenever idle, and **document why** with a substantive comment right on or directly above `bCanEverTick = true`.
- **Never** leave Unreal's default boilerplate comment (`// Set this to call Tick() every frame. You can turn this off to improve performance if you don't need it.`) as justification.
- **Never** call `UGameplayStatics::GetAllActorsOfClass` or synchronous `LoadObject` inside `Tick()` or `TickComponent()`.

```cpp
// BAD: Unjustified Tick + world scan + blocking load every frame
AMyEnemy::AMyEnemy()
{
    PrimaryActorTick.bCanEverTick = true; // Set this to call Tick() every frame.
}

void AMyEnemy::Tick(float DeltaTime)
{
    Super::Tick(DeltaTime);
    TArray<AActor*> Players;
    UGameplayStatics::GetAllActorsOfClass(GetWorld(), APlayerCharacter::StaticClass(), Players);
    UStaticMesh* Mesh = LoadObject<UStaticMesh>(nullptr, TEXT("/Game/Meshes/Alert.Alert"));
}

// GOOD: Tick disabled, event/timer-driven, cached target, async soft ref
AMyEnemy::AMyEnemy()
{
    PrimaryActorTick.bCanEverTick = false;
}

void AMyEnemy::BeginPlay()
{
    Super::BeginPlay();
    GetWorldTimerManager().SetTimer(ScanTimerHandle, this, &AMyEnemy::EvaluateTarget, 0.25f, true);
}
```

When a class truly requires Tick:

```cpp
// Tick required: integrates continuous spring-damper camera sway each rendered frame
PrimaryActorTick.bCanEverTick = true;
```

---

## 2. Mass Entity (Unreal's ECS) & Data-Oriented Design

Spawning thousands of `ACharacter` or `AActor` instances overwhelms the game thread with `UObject` overhead, `UCharacterMovementComponent` updates, capsule sweeps, skeletal evaluations, and actor channel replication.

| Scale / Use Case | Recommended Architecture |
| --- | --- |
| Hero characters, bosses, interactive story NPCs, complex physics/ragdoll | `ACharacter` / `AActor` + GAS + Behavior/StateTree |
| Static or purely visual repeated props / foliage / simple debris | `UInstancedStaticMeshComponent` (ISM / HISM) or Niagara |
| **Crowds, traffic, swarms, RTS units, hundreds–thousands of background AI agents** | **Mass Entity** (`FMassFragment`, `FMassTag`, `FMassConstSharedFragment`, `FMassProcessor`, `FMassEntityQuery`) |

### Mass Entity Best Practices
- Pack hot per-entity data into compact **`FMassFragment`** structs (no `UObject*` pointers unless strictly necessary).
- Use zero-size **`FMassTag`** structs for fast archetype filtering (e.g., `FEnemyIsStunnedTag`).
- Use **`FMassConstSharedFragment`** for immutable data shared across thousands of entities (speeds, mesh configs, faction rules).
- Execute batched logic inside **`UMassProcessor`** using **`FMassEntityQuery`** and `ForEachEntityChunk(...)` so memory streams linearly through CPU cache.
- Pair Mass with **MassRepresentation** LODs (switching smoothly from ISM/VAT crowds at distance to full actors only near the player).

---

## 3. UI & Input Systems

### CommonUI Over Raw UMG
- Default to **CommonUI** (`UCommonActivatableWidget`, `UCommonButtonBase`, `UCommonActionWidget`, `UCommonGameViewportClient`) for menus, HUD layers, and modal stacks.
- **Why:** Raw UMG forces hand-rolled focus restoration, back-button routing, platform icon swapping, and mouse-vs-gamepad mode transitions. CommonUI handles input routing stacks, automatic focus management, and cross-platform glyph/action tables natively.

### Enhanced Input System (No Legacy Mappings)
- Always use **Enhanced Input** (`UInputMappingContext`, `UInputAction`, `UEnhancedInputLocalPlayerSubsystem`, `UEnhancedInputComponent::BindAction`).
- Never generate legacy Axis/Action mappings (`BindAxis` / `BindAction` on raw `UInputComponent`).
- Organize contexts modularly (e.g., `IMC_Default`, `IMC_Vehicle`, `IMC_UI`) with explicit priorities so contexts add/remove cleanly without branching `if (bInMenu)` checks everywhere.

---

## 4. Gameplay & Rendering Performance

### Gameplay Ability System (GAS)
- Recommend **GAS** (`UAbilitySystemComponent`, `UGameplayAbility`, `UGameplayEffect`, `UAttributeSet`, Gameplay Tags, Gameplay Cues) whenever a project needs scalable combat, skills, buffs/debuffs, cooldowns, resource costs, or multiplayer ability replication/prediction.
- Avoid scattering ad-hoc boolean flags (`bCanDash`, `bIsStunned`, `bIsInvulnerable`) and manual `FTimerHandle` cooldown maps across character subclasses; model states with **Gameplay Tags**.

### Material Instances Over Duplicate Base Materials
- **Never** duplicate a base `UMaterial` just to change color, roughness, tiling, or a texture slot—each base material compiles separate shader permutations, increasing shader compile time, disk size, and runtime draw-state changes.
- Expose parameters in one master `UMaterial` and derive **`UMaterialInstanceConstant`** (author-time) or **`UMaterialInstanceDynamic`** (runtime tweaks).

### Soft Object References (`TSoftObjectPtr`) & Async Loading
- Avoid hard `UPROPERTY` pointers (`UStaticMesh*`, `UTexture2D*`, `TSubclassOf<AActor>`) to heavy optional content on frequently loaded classes—hard references pull entire dependency chains into memory synchronously at load time.
- Use **`TSoftObjectPtr<T>`** / **`TSoftClassPtr<T>`** paired with `FStreamableManager::RequestAsyncLoad` (or `UAssetManager` Primary Assets) to stream assets asynchronously without frame hitches.
- Always avoid synchronous `LoadObject<T>()` / `LoadSynchronous()` in gameplay hot paths.

---

## 5. Verification Checklist

Before finishing any Unreal C++ task, run:

```bash
python3 scripts/verify_unreal.py <path-to-cpp-dir>
```

Confirm:
- Exit code is `0` (zero errors).
- Every `bCanEverTick = true` has a substantive justifying comment (or is switched to `false` with timers/delegates).
- No `GetAllActorsOfClass` or `LoadObject` calls appear inside `Tick()` or `TickComponent()`.
- Input uses Enhanced Input, multi-platform UI uses CommonUI, large crowds recommend Mass Entity, and optional heavy assets use `TSoftObjectPtr`.
