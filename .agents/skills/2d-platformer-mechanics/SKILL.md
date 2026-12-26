---
name: 2d-platformer-mechanics
description: Architect responsive, zero-allocation 2D platformer movement and game feel including Update/FixedUpdate input separation, Coyote Time, jump buffering, variable jump height, wall-sliding, wall-jumping, dash with i-frames, NonAlloc LayerMask collision checks, and camera lookahead/deadzones.
---

# 2D Platformer Mechanics & Game Feel

Use this skill whenever designing, tuning, or implementing 2D character movement, platformer controls, wall/dash mechanics, collision detection, or 2D follow cameras.

## Proactive Advisory Triggers

Before writing code, **warn the user and recommend the proper pattern** if the request asks for:
- Applying `Rigidbody2D` velocity/forces directly inside `Update()` → enforce **sampling input in `Update()` or Input System callbacks, applying physics strictly in `FixedUpdate()`**.
- Legacy `Input.GetAxisRaw` / `Input.GetButtonDown` / `Input.GetKeyDown` polling → recommend the **Unity Input System** (`InputActionReference` + named callbacks for gamepad/keyboard/touch, deadzones, and rebinding).
- Ground/wall detection using `OnCollisionEnter2D` + `gameObject.tag == "Ground"` or allocating `OverlapBoxAll` / `RaycastAll` every frame → enforce **`Physics2D.BoxCastNonAlloc` / `OverlapBoxNonAlloc` with dedicated `LayerMask`s**.
- Naive instant jump/stop logic with no grace windows → recommend **Coyote Time**, **Jump Buffering**, **Variable Jump Height**, and tuned acceleration curves.
- Raw locked camera parenting (`camera.transform.parent = player`) → recommend **lookahead + vertical deadzone** smoothing to reduce motion sickness.

---

## 1. Physics & Input Separation

- **Sample input cleanly (Unity Input System preferred):** Bind `InputActionReference` callbacks (`started` / `canceled`) for discrete presses (`jump`, `dash`) and read continuous movement via `ReadValue<Vector2>()` in `Update()` (or `performed`/`canceled` callbacks), latching flags so taps are never dropped between fixed physics steps. Never subscribe anonymous lambdas—use named methods and unsubscribe symmetrically in `OnDisable()`.
- **Simulate strictly in `FixedUpdate()`:** Apply `Rigidbody2D` velocities, impulses, gravity scaling, and `NonAlloc` sensor checks inside `FixedUpdate()`, then consume/clear latched input flags carefully inside `FixedUpdate()`.
- **Data-driven tuning:** Keep speeds, timers, gravity multipliers, and cast dimensions in a **`ScriptableObject`** (or equivalent asset) instead of magic constants.
- **Unity version note:** Use `Rigidbody2D.linearVelocity` on Unity 6+ (`velocity` on Unity 2022/2023 LTS).

---

## 2. Responsive Platformer Feel (Game Juice)

Use these baseline starting ranges and expose them for designer tuning:

| Mechanic | Implementation Rule | Starting Range |
| --- | --- | --- |
| **Coyote Time** | Reset `coyoteTimer` while grounded; decrement while airborne. Allow jumping while `coyoteTimer > 0f`, then set it to `0f` on jump so double-jumps cannot occur. | `0.08–0.15 s` |
| **Jump Buffering** | Set `jumpBufferTimer` on jump press; decrement each physics step. Trigger jump immediately if `jumpBufferTimer > 0f` when grounded (or in Coyote window). | `0.08–0.12 s` (~`0.1 s`) |
| **Variable Jump Height** | On early jump button release while rising (`vy > 0f`), cut upward velocity (`vy *= cutMultiplier`) or raise upward gravity temporarily. Pair with heavier fall gravity and a clamped terminal fall speed for snappy arcs. | Cut `0.45–0.55×`, Fall gravity `1.8–2.5×`, Apex hang `0.6–0.85×` |
| **Wall-Sliding** | While airborne, touching a wall probe, falling, and pressing toward the wall (or within a short stick grace window), clamp downward speed to `-wallSlideSpeed`. | `-2.0` to `-3.5 u/s` |
| **Wall-Jumping** | Launch diagonally away from the wall normal (`(wallNormalX * vx, vy)`). Apply a brief **horizontal input lock** (or smooth accel curve) so holding back toward the wall does not kill the kick-off arc immediately. Also grant a tiny wall-coyote grace window (`0.08–0.12 s`). | Lock `0.08–0.15 s` |
| **Dash Mechanics** | Fixed duration, **`gravityScale = 0f`** during dash (always restore cleanly on exit, cancel, or `OnDisable`), fixed directional velocity (cardinal/8-way or facing), optional **invulnerability frames (i-frames)** via hurtbox flag/layer, cooldown, and **air-dash charge reset** on ground or wall contact. | Duration `0.12–0.20 s`, Cooldown `0.20–0.50 s` |

### Extra Feel Polish (When Appropriate)
- **Corner Correction / Head-Bonk Nudge:** If only the extreme outer pixels of the player's top collider clip a ceiling edge while rising, gently nudge horizontally around the corner instead of halting momentum.
- **Separate Ground vs. Air Acceleration:** Crisp ground accel/decel for precision stops; slightly gentler air accel to preserve momentum while still enabling mid-air adjustment.

---

## 3. Collision Detection & Camera

### Zero-Alloc `LayerMask` Probes
- **Never** rely on raw tag string comparisons (`gameObject.tag == "Ground"`, `CompareTag` inside noisy multi-contact callbacks) for core floor/wall state.
- Use dedicated **`LayerMask`** assets (`_groundMask`, `_wallMask`) with **`Physics2D.BoxCastNonAlloc`** or **`Physics2D.OverlapBoxNonAlloc`** writing into pre-allocated `readonly RaycastHit2D[]` / `readonly Collider2D[]` buffers.
- Inset the foot box width slightly narrower than the capsule/box collider (to prevent walls from registering as floors) and inset wall sensors vertically (to prevent floors from registering as walls).
- Use a frictionless `PhysicsMaterial2D` (`friction = 0`, `bounciness = 0`) on the player's side collider so pressing into vertical walls never snags mid-air.

### 2D Platformer Camera
- **Horizontal Lookahead:** Smoothly offset the camera target slightly ahead of facing/velocity direction so players always see upcoming hazards and gaps.
- **Vertical Deadzone:** Ignore small vertical hops inside a deadzone window; only pan vertically when the player leaves the deadzone or lands on a meaningfully different elevation. This prevents seasick bobbing on repeated jumps.
- **Decouple camera smoothing** (e.g., Cinemachine framing transposer or `LateUpdate` damped tracking) from `FixedUpdate` physics to avoid micro-jitter.

---

## 4. Reference Architecture (Zero-Alloc C# Pattern)

```csharp
using UnityEngine;
using UnityEngine.InputSystem;

[RequireComponent(typeof(Rigidbody2D))]
public sealed class PlatformerMotor2D : MonoBehaviour
{
    [Header("Input (Unity Input System)")]
    [SerializeField] private InputActionReference _moveAction;
    [SerializeField] private InputActionReference _jumpAction;
    [SerializeField] private InputActionReference _dashAction;

    [Header("Movement")]
    [SerializeField] private float _maxRunSpeed = 9f;
    [SerializeField] private float _groundAccel = 65f;
    [SerializeField] private float _airAccel = 40f;

    [Header("Jump & Feel")]
    [SerializeField] private float _jumpVelocity = 15f;
    [SerializeField] private float _coyoteTime = 0.12f;
    [SerializeField] private float _jumpBufferTime = 0.10f;
    [SerializeField] private float _jumpCutMultiplier = 0.5f;
    [SerializeField] private float _fallGravityMultiplier = 2.0f;
    [SerializeField] private float _maxFallSpeed = 20f;

    [Header("Wall")]
    [SerializeField] private float _wallSlideSpeed = 2.8f;
    [SerializeField] private Vector2 _wallJumpVelocity = new Vector2(10f, 14f);
    [SerializeField] private float _wallJumpLockTime = 0.12f;

    [Header("Dash")]
    [SerializeField] private float _dashSpeed = 22f;
    [SerializeField] private float _dashDuration = 0.15f;
    [SerializeField] private float _dashCooldown = 0.35f;

    [Header("Sensors")]
    [SerializeField] private LayerMask _groundMask;
    [SerializeField] private LayerMask _wallMask;
    [SerializeField] private Vector2 _groundBoxSize = new Vector2(0.65f, 0.12f);
    [SerializeField] private Vector2 _groundOffset = new Vector2(0f, -0.52f);
    [SerializeField] private Vector2 _wallBoxSize = new Vector2(0.12f, 0.65f);
    [SerializeField] private float _wallOffsetX = 0.36f;

    private Rigidbody2D _rb;
    private float _baseGravityScale;
    private readonly Collider2D[] _probeHits = new Collider2D[4];

    // Input latched via Input System callbacks / Update(), consumed in FixedUpdate()
    private float _moveInputX;
    private bool _jumpBufferRequested;
    private bool _jumpCutRequested;
    private bool _dashRequested;

    // Simulation timers & state
    private float _coyoteTimer;
    private float _jumpBufferTimer;
    private float _wallJumpLockTimer;
    private float _dashTimer;
    private float _dashCooldownTimer;
    private int _facing = 1;
    private int _wallDir;
    private bool _isGrounded;
    private bool _isWallSliding;
    private bool _canAirDash = true;
    public bool IsInvulnerable { get; private set; }

    private void Awake()
    {
        _rb = GetComponent<Rigidbody2D>();
        _baseGravityScale = _rb.gravityScale;
    }

    private void OnEnable()
    {
        // Note: prefer enabling/disabling the ActionMap on PlayerInput or an InputReader owner.
        if (_jumpAction != null && _jumpAction.action != null)
        {
            _jumpAction.action.started += OnJumpStarted;
            _jumpAction.action.canceled += OnJumpCanceled;
        }
        if (_dashAction != null && _dashAction.action != null)
        {
            _dashAction.action.started += OnDashStarted;
        }
    }

    private void OnDisable()
    {
        if (_jumpAction != null && _jumpAction.action != null)
        {
            _jumpAction.action.started -= OnJumpStarted;
            _jumpAction.action.canceled -= OnJumpCanceled;
        }
        if (_dashAction != null && _dashAction.action != null)
        {
            _dashAction.action.started -= OnDashStarted;
        }

        _rb.gravityScale = _baseGravityScale;
        IsInvulnerable = false;
    }

    private void Update()
    {
        if (_moveAction != null && _moveAction.action != null)
        {
            _moveInputX = _moveAction.action.ReadValue<Vector2>().x;
            if (Mathf.Abs(_moveInputX) > 0.01f) _facing = _moveInputX > 0f ? 1 : -1;
        }
    }

    private void OnJumpStarted(InputAction.CallbackContext context) => _jumpBufferRequested = true;
    private void OnJumpCanceled(InputAction.CallbackContext context) => _jumpCutRequested = true;
    private void OnDashStarted(InputAction.CallbackContext context) => _dashRequested = true;

    private void FixedUpdate()
    {
        float dt = Time.fixedDeltaTime;
        Vector2 pos = _rb.position;

        // 1. NonAlloc LayerMask sensors
        _isGrounded = Physics2D.OverlapBoxNonAlloc(pos + _groundOffset, _groundBoxSize, 0f, _probeHits, _groundMask) > 0;
        bool touchRight = Physics2D.OverlapBoxNonAlloc(pos + new Vector2(_wallOffsetX, 0f), _wallBoxSize, 0f, _probeHits, _wallMask) > 0;
        bool touchLeft = Physics2D.OverlapBoxNonAlloc(pos + new Vector2(-_wallOffsetX, 0f), _wallBoxSize, 0f, _probeHits, _wallMask) > 0;
        _wallDir = touchRight ? 1 : (touchLeft ? -1 : 0);

        // 2. Latch timers & resets
        if (_jumpBufferRequested) { _jumpBufferTimer = _jumpBufferTime; _jumpBufferRequested = false; }
        else _jumpBufferTimer = Mathf.Max(0f, _jumpBufferTimer - dt);

        if (_isGrounded)
        {
            _coyoteTimer = _coyoteTime;
            _canAirDash = true;
        }
        else
        {
            _coyoteTimer = Mathf.Max(0f, _coyoteTimer - dt);
            if (_wallDir != 0) _canAirDash = true;
        }

        _wallJumpLockTimer = Mathf.Max(0f, _wallJumpLockTimer - dt);
        _dashCooldownTimer = Mathf.Max(0f, _dashCooldownTimer - dt);

        // 3. Dash state (zero gravity + optional i-frames)
        if (_dashRequested)
        {
            _dashRequested = false;
            if (_dashTimer <= 0f && _dashCooldownTimer <= 0f && (_isGrounded || _canAirDash))
            {
                if (!_isGrounded) _canAirDash = false;
                _dashTimer = _dashDuration;
                _dashCooldownTimer = _dashCooldown;
                _rb.gravityScale = 0f;
                IsInvulnerable = true;
                _rb.linearVelocity = new Vector2(_facing * _dashSpeed, 0f);
                return;
            }
        }

        if (_dashTimer > 0f)
        {
            _dashTimer -= dt;
            if (_dashTimer <= 0f)
            {
                _rb.gravityScale = _baseGravityScale;
                IsInvulnerable = false;
            }
            return;
        }

        Vector2 vel = _rb.linearVelocity;

        // 4. Horizontal movement with wall-jump input lock
        if (_wallJumpLockTimer <= 0f)
        {
            float targetX = _moveInputX * _maxRunSpeed;
            float accel = _isGrounded ? _groundAccel : _airAccel;
            vel.x = Mathf.MoveTowards(vel.x, targetX, accel * dt);
        }

        // 5. Wall-slide clamp
        bool pushingIntoWall = _wallDir != 0 && Mathf.Sign(_moveInputX) == _wallDir && Mathf.Abs(_moveInputX) > 0.01f;
        _isWallSliding = !_isGrounded && pushingIntoWall && vel.y < 0f;
        if (_isWallSliding) vel.y = Mathf.Max(vel.y, -_wallSlideSpeed);

        // 6. Jump / Wall-jump execution
        if (_jumpBufferTimer > 0f)
        {
            if (_coyoteTimer > 0f)
            {
                vel.y = _jumpVelocity;
                _coyoteTimer = 0f;
                _jumpBufferTimer = 0f;
            }
            else if (!_isGrounded && _wallDir != 0)
            {
                vel = new Vector2(-_wallDir * _wallJumpVelocity.x, _wallJumpVelocity.y);
                _facing = -_wallDir;
                _wallJumpLockTimer = _wallJumpLockTime;
                _jumpBufferTimer = 0f;
            }
        }

        // 7. Variable jump height & fall gravity
        if (_jumpCutRequested)
        {
            _jumpCutRequested = false;
            if (vel.y > 0f) vel.y *= _jumpCutMultiplier;
        }

        _rb.gravityScale = vel.y < 0f && !_isWallSliding ? _baseGravityScale * _fallGravityMultiplier : _baseGravityScale;
        vel.y = Mathf.Max(vel.y, -_maxFallSpeed);

        _rb.linearVelocity = vel;
    }
}
```

> Note: On Unity 2022/2023 LTS, replace `linearVelocity` with `velocity`. Make sure the owning `PlayerInput` (or an input-reader component) enables the `Gameplay` `InputActionMap`. For throwaway prototypes using the legacy Input Manager, swap the action references for `Input.Get*` polling in `Update()`.

---

## 5. Verification Checklist

Before finishing any 2D platformer task:
- Confirm input uses the Unity Input System (`InputActionReference` + symmetrical `OnEnable`/`OnDisable` callbacks) and `Rigidbody2D` simulation runs strictly in `FixedUpdate()`.
- Confirm ground/wall checks use `NonAlloc` queries + `LayerMask`s (no tag strings).
- Run `python3 scripts/verify_unity.py <path-to-cs-dir>` and verify exit code `0`.
