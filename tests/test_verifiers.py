#!/usr/bin/env python3
"""Regression tests for scripts/verify_unity.py and scripts/verify_unreal.py."""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VERIFY_UNITY = ROOT / "scripts" / "verify_unity.py"
VERIFY_UNREAL = ROOT / "scripts" / "verify_unreal.py"


def run_verifier(script: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(script), *args],
        capture_output=True,
        text=True,
        check=False,
    )


class VerifierTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="gamedev_harness_tests_"))

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def write_file(self, rel_path: str, content: str) -> Path:
        path = self.tmp / rel_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path

    def test_unity_clean_file_passes(self) -> None:
        target = self.write_file(
            "unity_clean/Player.cs",
            """using System.Collections;
using UnityEngine;
public class Player : MonoBehaviour
{
    private Rigidbody2D _rb;
    private Camera _cam;
    private MeshRenderer _renderer;
    private readonly Collider2D[] _hits = new Collider2D[8];
    private readonly WaitForSeconds _delay = new WaitForSeconds(0.5f);
    [SerializeField] private LayerMask _mask;

    private void Awake()
    {
        _rb = GetComponent<Rigidbody2D>();
        _cam = Camera.main;
        _renderer = GetComponent<MeshRenderer>();
        var mat = _renderer.sharedMaterial;
        if (mat != null) { }
    }

    private IEnumerator Pulse()
    {
        yield return _delay;
    }

    private void Update()
    {
        // GetComponent<Transform>() GameObject.Find("X") $"ignored"
        float dt = Time.deltaTime;
        Vector3 offset = new Vector3(_hits.Length * dt, 0f, 0f);
        string s = "Camera.main .Where(x => x) Debug.Log(1)";
        if (s.Length > 0 && _rb != null && _cam != null && offset.x >= 0f && CompareTag("Player")) { }
    }

    private void FixedUpdate()
    {
        int n = Physics2D.OverlapBoxNonAlloc(transform.position, Vector2.one, 0f, _hits, _mask);
        Collider2D single = Physics2D.OverlapBox(transform.position, Vector2.one, 0f, _mask);
        if (n > 0 && single != null) { }
    }
}
""",
        )
        res = run_verifier(VERIFY_UNITY, str(target))
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn("PASS (0 error(s), 0 warning(s))", res.stdout)

    def test_unity_hot_loop_errors(self) -> None:
        target = self.write_file(
            "unity_err/Bad.cs",
            """using System.Linq;
using UnityEngine;
public class Bad : MonoBehaviour
{
    private void Update()
    {
        var rb = GetComponent<Rigidbody>();
        var byName = GetComponent("Rigidbody");
        var byType = GetComponent(typeof(Collider));
        var p = GameObject.Find("Player");
        var old = FindObjectOfType<GameManager>();
        var modern = FindFirstObjectByType<GameManager>();
        var cam = Camera.main;
        var list = new[] { 1, 2 }.Where(x => x > 1).OrderBy(x => x).ToArray();
        bool any = list.Any(x => x > 0);
        var hits = Physics.OverlapSphere(transform.position, 3f);
        var hits2d = Physics2D.RaycastAll(transform.position, Vector2.right, 5f);
        var msg = $"Comp={GetComponent<Collider>()}";
    }
    private void FixedUpdate() => GetComponent<Rigidbody2D>();
}
""",
        )
        res = run_verifier(VERIFY_UNITY, str(target))
        self.assertEqual(res.returncode, 1, res.stdout)
        for code in ("UNITY001", "UNITY002", "UNITY003", "UNITY004", "UNITY005", "UNITY006", "UNITY007", "UNITY107", "UNITY109"):
            self.assertIn(code, res.stdout)
        self.assertIn('GetComponent("Rigidbody")', res.stdout)
        self.assertIn("GetComponent(typeof(Collider))", res.stdout)
        self.assertIn(".OrderBy(", res.stdout)
        self.assertIn("FixedUpdate()", res.stdout)

    def test_unity_warnings_and_strict_mode(self) -> None:
        target = self.write_file(
            "unity_warn/Warnings.cs",
            """using System.Collections;
using System.Collections.Generic;
using System.Text;
using UnityEngine;
public class Warnings : MonoBehaviour
{
    private MeshRenderer _meshRenderer;

    private void Start()
    {
        var asset = Resources.Load<GameObject>("Enemy");
        SendMessage("OnReady");
        var mat = _meshRenderer.material;
    }

    private IEnumerator WaitLoop()
    {
        yield return new WaitForSeconds(0.25f);
    }

    private void Update()
    {
        Debug.Log("tick");
        var temp = new List<int>();
        var sb = new StringBuilder();
        var buf = new int[8];
        var obj = Instantiate(gameObject);
        var text = $"Count={temp.Count}";
        var formatted = string.Format("{0}", buf.Length);
        if (gameObject.tag == "Player" && sb != null && formatted.Length > 0) { }
    }

    private void LateUpdate()
    {
        // empty except comment
    }
}
""",
        )
        res_default = run_verifier(VERIFY_UNITY, str(target))
        self.assertEqual(res_default.returncode, 0, res_default.stdout)
        for code in (
            "UNITY101",
            "UNITY102",
            "UNITY103",
            "UNITY104",
            "UNITY105",
            "UNITY106",
            "UNITY107",
            "UNITY109",
            "UNITY110",
            "UNITY111",
            "UNITY112",
        ):
            self.assertIn(code, res_default.stdout)

        res_strict = run_verifier(VERIFY_UNITY, "--strict", str(target))
        self.assertEqual(res_strict.returncode, 1, res_strict.stdout)

    def test_unity_legacy_input_warning(self) -> None:
        target = self.write_file(
            "unity_input/LegacyInput.cs",
            """using UnityEngine;
public class LegacyInput : MonoBehaviour
{
    private void Update()
    {
        float move = Input.GetAxisRaw("Horizontal");
        if (move > 0f) { }
    }
}
""",
        )
        res = run_verifier(VERIFY_UNITY, str(target))
        self.assertEqual(res.returncode, 0, res.stdout)
        self.assertIn("UNITY108", res.stdout)

    def test_unreal_clean_file_passes(self) -> None:
        self.write_file(
            "ue_clean/Clean.h",
            """#pragma once
class AClean {
public:
    AClean();
    virtual void Tick(float DeltaTime) override {
        // UGameplayStatics::GetAllActorsOfClass(GetWorld(), AActor::StaticClass(), Actors);
        // LoadObject<UStaticMesh>(nullptr, TEXT("/Game/X"));
        // Cast<APawn>(Owner);
    }
};
""",
        )
        self.write_file(
            "ue_clean/Clean.cpp",
            """#include "Clean.h"
AClean::AClean()
{
    PrimaryActorTick.bCanEverTick = false;
}

class ASpringCam {
public:
    ASpringCam()
    {
        PrimaryActorTick.bCanEverTick = true; // Tick required: continuous spring camera damping
    }
    void SetupInput(UEnhancedInputComponent* EnhancedInputComponent)
    {
        EnhancedInputComponent->BindAction(JumpAction, ETriggerEvent::Started, this, &ASpringCam::Jump);
        CastChecked<UEnhancedInputComponent>(InputComponent)->BindAction(MoveAction, ETriggerEvent::Triggered, this, &ASpringCam::Move);
    }
};

class ABlockCommented {
public:
    ABlockCommented()
    {
        /*
         * Tick required: procedural IK foot solver updates each frame
         */
        PrimaryActorTick.bCanEverTick = true;
    }
};
""",
        )
        res = run_verifier(VERIFY_UNREAL, str(self.tmp / "ue_clean"))
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn("PASS (0 error(s), 0 warning(s))", res.stdout)

    def test_unreal_errors_and_warnings(self) -> None:
        self.write_file(
            "ue_bad/Bad.cpp",
            """ABad::ABad()
{
    PrimaryActorTick.bCanEverTick = true; // Set this to call Tick() every frame. You can turn this off to improve performance if you don't need it.
}

ABad::ABad(int)
{
    PrimaryActorTick.bCanEverTick = true;
}

void ABad::BeginPlay()
{
    auto* Asset = SoftAsset.LoadSynchronous();
    EnhancedInputComponent->BindAction(JumpAction, ETriggerEvent::Started, this, &ABad::Jump);
    PlayerInputComponent->BindAction("LegacyJump", IE_Pressed, this, &ABad::OldJump);
    InputComponent->BindAxis("MoveForward", this, &ABad::MoveForward);
}

void ABad::Tick(float DeltaTime)
{
    Super::Tick(DeltaTime);
    UGameplayStatics::GetAllActorsOfClass(GetWorld(), AActor::StaticClass(), Actors);
    UStaticMesh* Mesh = LoadObject<UStaticMesh>(nullptr, TEXT("/Game/Meshes/Cube.Cube"));
    auto* Sync = SoftMesh.LoadSynchronous();
    GetWorld()->SpawnActor<AActor>();
    auto* PC = UGameplayStatics::GetPlayerCharacter(GetWorld(), 0);
    auto* Typed = Cast<APawn>(PC);
}

void UBadComp::TickComponent(float DeltaTime, ELevelTick TickType, FActorComponentTickFunction* ThisTickFunction)
{
    UGameplayStatics::GetAllActorsOfClass(GetWorld(), AActor::StaticClass(), Actors);
}
""",
        )
        res = run_verifier(VERIFY_UNREAL, str(self.tmp / "ue_bad"))
        self.assertEqual(res.returncode, 1, res.stdout)
        for code in ("UE001", "UE002", "UE003", "UE004", "UE101", "UE102", "UE103", "UE104", "UE105"):
            self.assertIn(code, res.stdout)
        self.assertIn("TickComponent()", res.stdout)
        self.assertNotIn("EnhancedInputComponent->BindAction", res.stdout)
        self.assertIn("PlayerInputComponent->BindAction", res.stdout)


if __name__ == "__main__":
    unittest.main()
