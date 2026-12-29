# GameDev Agent Harness

[![GameDev Harness Verification](https://github.com/Mehrdadgame/GAMEDEV_HARNESS/actions/workflows/verify-harness.yml/badge.svg)](https://github.com/Mehrdadgame/GAMEDEV_HARNESS/actions/workflows/verify-harness.yml)

A harness-agnostic repository that turns coding agents (**Google Antigravity**, **OpenAI Codex**, and **Claude Code**) into a **Senior Game Engine Architect & Performance Engineer**.

Instead of blindly generating legacy, inaccessible, or GC-heavy game code, the agent loads domain-specific skills on demand, proactively warns against suboptimal patterns, proposes modern scalable alternatives, enforces engine-version/pragmatism/output-contract guardrails, and runs automated Python static verifiers before completing any task.

---

## Repository Structure

```text
GAMEDEV_HARNESS/
├── AGENTS.md                                      # Master router & global rules
├── README.md                                      # Setup & usage guide
├── .github/
│   └── workflows/
│       └── verify-harness.yml                     # CI workflow running tests & static checks
├── .agents/
│   └── skills/
│       ├── unity-architecture-perf/
│       │   └── SKILL.md                           # Unity UI Toolkit, ECS/DOTS, Zero-Alloc, Pooling
│       ├── unreal-architecture-perf/
│       │   └── SKILL.md                           # Unreal C++ vs BP, Mass Entity, CommonUI, GAS
│       ├── game-ui-ux/
│       │   └── SKILL.md                           # Cross-engine UI/UX, focus, safe area, a11y, i18n
│       ├── rive-interactive-ui/
│       │   └── SKILL.md                           # Rive State Machines, Data Binding, runtime perf
│       ├── bot-ai-architecture/
│       │   └── SKILL.md                           # FSM/BT/StateTree/Utility/GOAP, perception, tokens
│       ├── 2d-platformer-mechanics/
│       │   └── SKILL.md                           # Wall-sliding, Dash, Coyote Time, FixedUpdate physics
│       └── rendering-shaders-vfx/
│           └── SKILL.md                           # 3D platform budgets, LODs, URP/HDRP, Lumen/Nanite, VFX
├── scripts/
│   ├── verify_unity.py                            # Static analyzer for Unity C# anti-patterns
│   └── verify_unreal.py                           # Static analyzer for Unreal C++ anti-patterns
└── tests/
    └── test_verifiers.py                          # Regression tests for both static verifiers
```

---

## Quick Install

Clone [GAMEDEV_HARNESS](https://github.com/Mehrdadgame/GAMEDEV_HARNESS) and copy `AGENTS.md`, `.agents/`, and `scripts/` into the root of your existing Unity or Unreal project.

**macOS / Linux:**

```bash
git clone https://github.com/Mehrdadgame/GAMEDEV_HARNESS.git
cp -r GAMEDEV_HARNESS/AGENTS.md GAMEDEV_HARNESS/.agents GAMEDEV_HARNESS/scripts /path/to/your-game-project/
```

**Windows (PowerShell):**

```powershell
git clone https://github.com/Mehrdadgame/GAMEDEV_HARNESS.git
Copy-Item -Recurse -Force GAMEDEV_HARNESS\AGENTS.md, GAMEDEV_HARNESS\.agents, GAMEDEV_HARNESS\scripts -Destination C:\path\to\your-game-project\
```

To pull future rule and verifier updates, run `git pull` inside your cloned `GAMEDEV_HARNESS` folder and overwrite `AGENTS.md`, `.agents/`, and `scripts/` in your project root. For automated checks on your game repo's pull requests, see the [CI Integration](#ci-integration-in-your-game-repo-github-actions) snippet below.

---

## Harness Compatibility

| Agent / Tool | How It Loads This Harness |
| --- | --- |
| **Google Antigravity** | Automatically reads `AGENTS.md` and discovers `.agents/skills/*/SKILL.md`. |
| **OpenAI Codex** | Automatically reads `AGENTS.md` at the repository root. |
| **Claude Code** | Create a `CLAUDE.md` at the repo root containing `@AGENTS.md` (or symlink `CLAUDE.md -> AGENTS.md`) so Claude Code follows the same rules and skills. |

### Optional Claude Code Bridge

```bash
printf '@AGENTS.md\n' > CLAUDE.md
```

---

## Skill Routing Guide (Including UI/UX & Bot AI)

The agent loads skills **on demand** and combines them across domains:

- **Unity systems / UI / Input System / ECS:** `unity-architecture-perf`
- **Unreal C++ / Mass Entity / CommonUI / GAS:** `unreal-architecture-perf`
- **Game UI/UX (HUDs, menus, focus/gamepad, safe areas, accessibility, localization):** `game-ui-ux` *(combined with `unity-architecture-perf` or `unreal-architecture-perf`, plus `rive-interactive-ui` when animated vector UI is needed)*
- **Animated vector UI & 2D rigs:** `rive-interactive-ui`
- **Bot / NPC AI (FSM, BT, StateTree, Utility AI, GOAP, perception, pathfinding, combat tokens):** `bot-ai-architecture` *(combined with `unity-architecture-perf` for ECS/DOTS at 500+ bots, or `unreal-architecture-perf` for Mass Entity + StateTree)*
- **2D Platformer movement & camera feel:** `2d-platformer-mechanics`
- **Rendering, Shaders, 3D Budgets & VFX (Mobile/Console/PC polygons, LODs, ASTC/BC7 textures, colliders, URP/HDRP, Lumen/Nanite, batching, overdraw):** `rendering-shaders-vfx` *(combined with `unity-architecture-perf` or `unreal-architecture-perf`)*

---

## How the Proactive Advisory Workflow Works

- **Request:** *"Build an inventory menu using a Unity World-Space Camera Canvas with hardcoded English text."*  
  **Agent response:** Loads `game-ui-ux` + `unity-architecture-perf`, warns about Canvas rebuilds and localization clipping, recommends **UI Toolkit + Localization Tables + gamepad focus stack**, and implements the scalable approach.
- **Request:** *"Write 800 zombie MonoBehaviours calling `FindObjectOfType` and `NavMesh.CalculatePath` every frame."*  
  **Agent response:** Loads `bot-ai-architecture` + `unity-architecture-perf`, recommends **ECS/DOTS** (or Hybrid pattern), staggered perception timers, and shared flow-field navigation.
- **Request:** *"Create a stamina bar and animated dialogue portraits using 60-frame PNG sprite sheets."*  
  **Agent response:** Notes memory/atlas bloat and blurry scaling, recommends **Rive** with State Machines and Data Binding.
- **Request:** *"Put our combat cooldowns, crowd AI, and movement loop in Blueprints with `Tick` enabled."*  
  **Agent response:** Recommends **C++** for core loops, **GAS** for abilities/cooldowns, **Mass Entity** for large crowds, and event/timer-driven logic instead of `bCanEverTick = true`.

---

## Automated Static Verifiers

Requires **Python 3.8+** (standard library only—no `pip install` needed). Pass `--strict` to fail on warnings as well as errors.

### Unity C# Verifier

```bash
python3 scripts/verify_unity.py path/to/Assets/Scripts
```

- **Errors (exit code `1`):** Inside `Update`, `FixedUpdate`, or `LateUpdate`:
  - `UNITY001`: `GetComponent<` / `GetComponents<` / `GetComponentInChildren<` / `GetComponentInParent<` (plus string/`typeof` overloads)
  - `UNITY002`: `GameObject.Find` / `FindWithTag` / `FindGameObjectWithTag` / `FindGameObjectsWithTag`
  - `UNITY003`: `FindObjectOfType` / `FindObjectsOfType`
  - `UNITY004`: `Camera.main`
  - `UNITY005`: LINQ (`.Where(`, `.Select(`, `.SelectMany(`, `.ToList(`, `.ToArray(`, `.ToDictionary(`, `.OrderBy*(`, `.GroupBy(`, `.Distinct(`, `.Any(`, `.FirstOrDefault(`, `.SingleOrDefault(`, `.LastOrDefault(`)
  - `UNITY006`: `FindFirstObjectByType` / `FindAnyObjectByType` / `FindObjectsByType`
  - `UNITY007`: Allocating physics queries (`Physics.*All`, `Physics.OverlapSphere/Box/Capsule`, `Physics2D.*All`)
- **Warnings (exit code `0`, or `1` with `--strict`):**
  - `UNITY101`: `Resources.Load` / `LoadAll` / `LoadAsync` (recommends **Addressables**)
  - `UNITY102`: Empty `Update()` / `FixedUpdate()` / `LateUpdate()` methods
  - `UNITY103`: `SendMessage` / `BroadcastMessage`
  - `UNITY104`: `Debug.Log` / `LogWarning` / `LogFormat` inside hot loops
  - `UNITY105`: `new List<` / `Dictionary<` / `HashSet<` / `Queue<` / `Stack<` / `StringBuilder` inside hot loops
  - `UNITY106`: `Instantiate` / `Destroy` inside hot loops (recommends `ObjectPool<T>`)
  - `UNITY107`: Interpolated strings (`$"..."`) or `string.Format`/`Concat` inside hot loops
  - `UNITY108`: Legacy `UnityEngine.Input` polling (`Input.GetAxis*`, `Input.GetButton*`, `Input.GetKey*`) — recommends **Unity Input System**
  - `UNITY109`: Array allocations (`new T[...]`, `new[]`) inside hot loops
  - `UNITY110`: `.tag ==` / `.tag !=` inside hot loops (allocates string copy; recommends `CompareTag()`)
  - `UNITY111`: `yield return new WaitForSeconds(Realtime)` (recommends caching in a field)
  - `UNITY112`: `*renderer.material` / `.materials` access (clones material, leaks memory, breaks batching)

### Unreal C++ Verifier

```bash
python3 scripts/verify_unreal.py path/to/Source
```

- **Errors (exit code `1`):**
  - `UE001`: `bCanEverTick = true` without a substantive inline or immediately preceding justifying comment (default Unreal boilerplate comments do not count)
  - `UE002`: `GetAllActorsOfClass` inside `Tick()` or `TickComponent()`
  - `UE003`: `LoadObject` inside `Tick()` or `TickComponent()`
  - `UE004`: `LoadSynchronous()` inside `Tick()` or `TickComponent()`
- **Warnings (exit code `0`, or `1` with `--strict`):**
  - `UE101`: `LoadSynchronous()` outside `Tick()` / `TickComponent()`
  - `UE102`: `SpawnActor` / `SpawnActorDeferred` inside `Tick()` / `TickComponent()`
  - `UE103`: `GetPlayerCharacter` / `GetPlayerPawn` / `GetPlayerController` inside `Tick()` / `TickComponent()`
  - `UE104`: Legacy input bindings (`BindAxis` or non-Enhanced `BindAction`)
  - `UE105`: `Cast<` inside `Tick()` / `TickComponent()`

### Running Regression Tests

```bash
python3 tests/test_verifiers.py
```

### Optional Engine Automated Tests (CLI)

The Python verifiers perform fast static analysis with no engine install required. If your game project includes unit/integration tests and you have Unity or Unreal installed locally (or on a CI runner), you can also run headless engine tests:

**Unity (EditMode / PlayMode):**

```bash
# Omit -quit so the Unity Test Framework exits cleanly after async tests finish
"$UNITY_EDITOR" -batchmode -nographics -projectPath /path/to/UnityProject \
  -runTests -testPlatform EditMode \
  -testResults TestResults-EditMode.xml -logFile -

"$UNITY_EDITOR" -batchmode -nographics -projectPath /path/to/UnityProject \
  -runTests -testPlatform PlayMode \
  -testResults TestResults-PlayMode.xml -logFile -
```

**Unreal Engine (Automation Tests):**

```bash
"$UE_EDITOR_CMD" /path/to/MyGame.uproject \
  -ExecCmds="Automation RunTests MyGame." \
  -TestExit="Automation Test Queue Empty" \
  -ReportExportPath="/path/to/MyGame/Saved/TestReports" \
  -unattended -nopause -NullRHI -nosplash -log
```

For GitHub Actions, run Unity tests with a licensed/GameCI runner (`game-ci/unity-test-runner`) and Unreal Automation Tests on a self-hosted runner that has the engine installed.

### CI Integration in Your Game Repo (GitHub Actions)

```yaml
name: GameDev Static Checks
on: [push, pull_request]
jobs:
  verify:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.11"
      - name: Verify Unity C#
        run: python3 scripts/verify_unity.py Assets/Scripts
      - name: Verify Unreal C++
        run: python3 scripts/verify_unreal.py Source
```

---

## Extending the Harness

1. **Add a new skill:** Create `.agents/skills/<skill-name>/SKILL.md` with YAML frontmatter (`name`, `description`) and actionable rules, then register it in the routing table inside `AGENTS.md`.
2. **Add a new verifier rule:** Add the pattern and remediation hint to `scripts/verify_unity.py` or `scripts/verify_unreal.py`, add a test case in `tests/test_verifiers.py`, and run `python3 tests/test_verifiers.py`.
