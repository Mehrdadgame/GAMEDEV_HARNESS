# GameDev Agent Harness

A harness-agnostic repository that turns coding agents (**Google Antigravity**, **OpenAI Codex**, and **Claude Code**) into a **Senior Game Engine Architect & Performance Engineer**.

Instead of blindly generating legacy or GC-heavy game code, the agent loads domain-specific skills on demand, proactively warns against suboptimal patterns, proposes modern scalable alternatives, and runs automated Python static verifiers before completing any task.

---

## Repository Structure

```text
gamedev-agent-harness/
├── AGENTS.md                                      # Master router & global rules
├── README.md                                      # Setup & usage guide
├── .agents/
│   └── skills/
│       ├── unity-architecture-perf/
│       │   └── SKILL.md                           # Unity UI Toolkit, ECS/DOTS, Zero-Alloc, Pooling
│       ├── unreal-architecture-perf/
│       │   └── SKILL.md                           # Unreal C++ vs BP, Mass Entity, CommonUI, GAS
│       ├── rive-interactive-ui/
│       │   └── SKILL.md                           # Rive State Machines, Data Binding, runtime perf
│       └── 2d-platformer-mechanics/
│           └── SKILL.md                           # Wall-sliding, Dash, Coyote Time, FixedUpdate physics
└── scripts/
    ├── verify_unity.py                            # Static analyzer for Unity C# anti-patterns
    └── verify_unreal.py                           # Static analyzer for Unreal C++ anti-patterns
```

---

## Setup & Harness Compatibility

Copy or clone this repository's `AGENTS.md`, `.agents/`, and `scripts/` into the root of your game project (or work directly inside this harness workspace).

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

## How the Proactive Advisory Workflow Works

When you ask for a feature, the agent checks the relevant skill before writing code:

- **Request:** *"Build an inventory menu using a Unity World-Space Camera Canvas."*  
  **Agent response:** Warns about uGUI Canvas rebuild overhead and layout costs for standard menus, recommends **UI Toolkit (UXML + USS + C# Data Binding)** unless diegetic 3D UI is specifically required, and implements the scalable approach.
- **Request:** *"Spawn 1,500 zombie MonoBehaviours with `Update()` chasing the player."*  
  **Agent response:** Flags main-thread cache-miss and lifecycle overhead, recommends **Unity ECS/DOTS (`ISystem` + `IJobEntity` + Burst)** or a **Hybrid Pattern** with pooled/instanced presentation.
- **Request:** *"Create a stamina bar and animated dialogue portraits using 60-frame PNG sprite sheets."*  
  **Agent response:** Notes memory/atlas bloat and blurry scaling, recommends **Rive** with State Machines and Data Binding for tiny resolution-independent vector assets.
- **Request:** *"Put our combat cooldowns, crowd AI, and movement loop in Blueprints with `Tick` enabled."*  
  **Agent response:** Recommends **C++** for core loops, **GAS** for abilities/cooldowns, **Mass Entity** for large crowds, and event/timer-driven logic instead of `bCanEverTick = true`.

---

## Automated Static Verifiers

Requires **Python 3.8+** (standard library only—no `pip install` needed).

### Unity C# Verifier

```bash
python3 scripts/verify_unity.py path/to/Assets/Scripts
```

Checks recursively for `.cs` files (skipping `Library`, `Temp`, `Obj`, `Builds`, etc.):
- **Errors (exit code `1`):** Inside `Update`, `FixedUpdate`, or `LateUpdate`:
  - `GetComponent<` (including `GetComponents<`, `GetComponentInChildren<`, `GetComponentInParent<`)
  - `GameObject.Find` (including `FindWithTag`, `FindGameObjectsWithTag`, `FindGameObjectWithTag`)
  - `FindObjectOfType` / `FindObjectsOfType`
  - `Camera.main`
  - LINQ calls (`.Where(`, `.Select(`, `.ToList(`)
- **Warnings (exit code `0`, or `1` with `--strict`):**
  - `Resources.Load` anywhere in C# (recommends **Addressables**)

### Unreal C++ Verifier

```bash
python3 scripts/verify_unreal.py path/to/Source
```

Checks recursively for `.cpp` and `.h` files (skipping `Intermediate`, `Binaries`, `DerivedDataCache`, `Saved`, etc.):
- **Errors (exit code `1`):**
  - `bCanEverTick = true` without a substantive inline or immediately preceding justifying comment (default Unreal boilerplate comments do not count)
  - `GetAllActorsOfClass` inside `Tick()` or `TickComponent()`
  - `LoadObject` inside `Tick()` or `TickComponent()`

### CI Integration Example (GitHub Actions)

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
2. **Add a new verifier rule:** Add the pattern and remediation hint to `scripts/verify_unity.py` or `scripts/verify_unreal.py`, and test against both clean and violating sample files before committing.
