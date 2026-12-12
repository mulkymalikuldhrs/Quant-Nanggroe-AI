# QNA dependency and license policy

Status: **ACTIVE for the Rust reconstruction readiness gate (Q6.3).**
Scope: Python runtime/research dependencies and Rust crates in this repository.
This policy is an engineering control, not legal advice.

## 1. License classes

| Class | Licenses | Disposition |
|---|---|---|
| Allow | MIT, Apache-2.0, BSD-2-Clause, BSD-3-Clause, ISC, MPL-2.0, PSF-2.0, Unlicense, Zlib | Use; record in the SBOM. |
| Allow with conditions | LGPL-2.1, LGPL-3.0 | Dynamic linking only; no vendored or modified LGPL source without review. |
| Deny | GPL-2.0, GPL-3.0, AGPL-3.0, SSPL, Commons Clause, non-commercial, "research only" | Do not add or distribute. |
| Review required | Unknown, empty, custom, or ambiguous declarations | May remain installed for local research; must not ship in a distributed artifact until a human records the license and disposition. |

`license_declared` in `SBOM_2026-12-07.json` is metadata, not a legal finding.
A package with no declaration is **review required**, never implicitly allowed.

## 2. Required evidence

- `plan/reports/q_gates/SBOM_2026-12-07.json` names every installed Python
  distribution and every locked Cargo package with version, declared license,
  and source/checksum where available.
- Rust `qna-risk-core` has no third-party crates. The `qna` front-door crate's
  registry set is recorded from `rust/app/Cargo.lock`.
- A dependency change must refresh the SBOM in the same change. CI must fail if
  a denied license appears.
- The current inventory contains many `UNKNOWN` Python declarations. They are a
  review backlog, not an approval. This is why the policy distinguishes
  **readiness** from **distribution clearance**.

## 3. Review procedure

1. Generate the SBOM from the pinned environment and both `Cargo.lock` files.
2. Classify every package by the table above.
3. For every `Review required` package, record the package, version, upstream
   license URL, and disposition in the change that introduces or upgrades it.
4. Deny the change if the package is in the deny class or if the license cannot
   be established before distribution.
5. Re-run the SBOM check after the change; the artifact is the evidence.

## 4. Reproducibility

The Rust release library is reproducible with the MSVC `/Brepro` linker flag:

```powershell
$env:CARGO_INCREMENTAL="0"
$env:SOURCE_DATE_EPOCH="1765065600"
$env:RUSTFLAGS="--remap-path-prefix=C:/qna_main=/src -C link-arg=/Brepro"
cargo build --release --locked --offline --target-dir target-repro-a
cargo build --release --locked --offline --target-dir target-repro-b
```

Both builds produced
`4fc4cc00035c2a48eb997072a5d1b7730bd1f6243d5bb757cae700fc38374500`
for `qna_risk_core.dll`. The flag is required on Windows; without it the PE
timestamp changes the hash even when the source is identical.

## 5. Enforcement boundaries

- This policy does not authorize live trading, capital, broker access, or
  strategy admission.
- A license review cannot weaken `CANONICAL.md` or any risk/permission gate.
- Generated SBOM files are evidence; regenerate rather than hand-edit them.
