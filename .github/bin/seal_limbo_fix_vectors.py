"""seal: run the x509-limbo regression vectors of the backported X.509 fix.

The main suite keeps 43.0.3's pinned x509-limbo fb3e03cd (fetch-vectors). The
upstream fix for CVE-2026-69249 (pyca commit 4a12cf49) bumps limbo to 8e1700f7
for its regression vectors, the four pathological::pathological-chain-* cases
(C2SP/x509-limbo #623). This script runs only those four vectors from a separate
8e1700f7 checkout, one at a time, through the unmodified 43.0.3
tests/x509/verification/test_limbo.py.

On the unpatched 43.0.3 base, three of them pass; the chain builder never
finishes pathological-chain-same-subject-same-key (the CVE-2026-69249 denial of
service itself). That vector runs when the fix's code is in the tree, and is
reported as deferred, with the reason, when it is not.

usage: seal_limbo_fix_vectors.py <limbo checkout> <work dir>
"""

from __future__ import annotations

import glob
import json
import os
import subprocess
import sys

VERIFICATION = "src/rust/cryptography-x509-verification/src"

# (testcase id, fix it needs or None, file holding the fix, code the fix adds)
VECTORS = [
    ("pathological::pathological-chain-distinct-subject-distinct-key", None, None, None),
    ("pathological::pathological-chain-same-subject-distinct-key", None, None, None),
    ("pathological::pathological-chain-distinct-subject-same-key", None, None, None),
    (
        "pathological::pathological-chain-same-subject-same-key",
        "CVE-2026-69249",
        f"{VERIFICATION}/policy/mod.rs",
        "budget.signature_check()",
    ),
]

PER_VECTOR_TIMEOUT = 240


def _python() -> str:
    """The nox session interpreter that has this tree's cryptography installed."""
    candidates = sorted(glob.glob(".nox/*/bin/python")) + sorted(
        glob.glob(".nox/*/Scripts/python.exe")
    )
    for py in candidates:
        probe = subprocess.run(
            [py, "-c", "import cryptography.x509.verification, pytest"],
            capture_output=True,
        )
        if probe.returncode == 0:
            return py
        print(probe.stderr.decode(errors="replace"), file=sys.stderr)
    sys.exit(f"no nox session interpreter with cryptography found in {candidates}")


def main() -> int:
    limbo_root, work = sys.argv[1], sys.argv[2]
    with open(os.path.join(limbo_root, "limbo.json"), encoding="utf-8") as f:
        limbo = json.load(f)
    by_id = {t["id"]: t for t in limbo["testcases"]}
    missing = [v[0] for v in VECTORS if v[0] not in by_id]
    assert not missing, f"vectors absent from this limbo revision: {missing}"

    python = _python()
    env = dict(os.environ, LLVM_PROFILE_FILE=os.path.join(work, "cov-%p.profraw"))
    results = []
    for vid, cve, path, marker in VECTORS:
        if cve is not None:
            with open(path, encoding="utf-8") as f:
                if marker not in f.read():
                    results.append(
                        (vid, "DEFERRED", f"needs the {cve} fix ({marker} in {path}), "
                         "absent from this unpatched tree; runs in the patched build")
                    )
                    continue
        case_dir = os.path.join(work, vid.replace("::", "__"))
        os.makedirs(case_dir, exist_ok=True)
        with open(os.path.join(case_dir, "limbo.json"), "w", encoding="utf-8") as f:
            json.dump(dict(limbo, testcases=[by_id[vid]]), f)
        cmd = [
            python, "-m", "pytest", "-p", "no:cacheprovider", "-v", "-rs",
            f"--x509-limbo-root={case_dir}",
            "tests/x509/verification/test_limbo.py",
        ]
        print(f"::group::{vid}", flush=True)
        try:
            rc = subprocess.run(cmd, env=env, timeout=PER_VECTOR_TIMEOUT).returncode
            status = "PASSED" if rc == 0 else "FAILED"
            detail = f"pytest exit {rc}"
        except subprocess.TimeoutExpired:
            status, detail = "FAILED", f"did not finish within {PER_VECTOR_TIMEOUT}s"
        print("::endgroup::", flush=True)
        results.append((vid, status, detail))

    print("x509-limbo 8e1700f7 fix-vector results (seal):")
    for vid, status, detail in results:
        print(f"  {status:8} {vid}: {detail}")
    passed = sum(1 for r in results if r[1] == "PASSED")
    failed = sum(1 for r in results if r[1] == "FAILED")
    deferred = sum(1 for r in results if r[1] == "DEFERRED")
    print(f"fix vectors: {passed} passed, {failed} failed, {deferred} deferred")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
