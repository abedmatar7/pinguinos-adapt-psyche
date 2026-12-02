#!/usr/bin/env python3
"""
Adapt LineageOS Xiaomi 12X (psyche) + sm8250-common device trees to Project-PenguinOS (AOSPA celerity / Android 17).

Features:
  1. Dynamically inspects Project-PenguinOS/android_vendor_aospa and device_qcom_common (when cloned)
     to detect exact vendor/aospa target product makefiles and potential QCOM path/module overlaps.
  2. Converts lineage_psyche.mk -> aospa_psyche.mk and rewrites AndroidProducts.mk for `lunch aospa_psyche-*`.
  3. Replaces vendor/lineage includes and common LineageOS-only product flags with AOSPA equivalents.
  4. Audits both device trees for remaining vendor.lineage.*, sepolicy, HAL, UDFPS, and kernel config issues.
  5. Generates .repo/local_manifests/psyche.xml and AUDIT_REPORT.md.
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import List, Tuple

SCAN_EXTENSIONS = {".mk", ".bp", ".xml", ".rc", ".te", ".sh", ".prop", ".txt", ".json"}

AUDIT_PATTERNS: List[Tuple[str, re.Pattern]] = [
    ("LineageOS vendor/config reference", re.compile(r"vendor/lineage|lineage[-_]")),
    ("LineageOS namespace / HAL / SDK", re.compile(r"vendor\.lineage\.|org\.lineageos\.|lineage-sdk")),
    ("LineageOS dependencies file", re.compile(r"lineage\.dependencies")),
    ("QCOM CAF path (check against device/qcom/common)", re.compile(r"hardware/qcom-caf/sm8250|vendor/qcom/opensource|device/qcom/sepolicy_vndr")),
    ("UDFPS / FOD customization hook", re.compile(r"udfps|Udfps|fod|FOD|fingerprint")),
    ("Kernel prebuilt vs inline config", re.compile(r"TARGET_KERNEL_|BOARD_KERNEL_|KERNEL_PREBUILT_DIR")),
]


def detect_aospa_target_mk(vendor_aospa_dir: Path | None) -> str:
    """Detect the exact AOSPA product makefile in vendor/aospa on celerity."""
    default_mk = "vendor/aospa/target/product/aospa-target.mk"
    if not vendor_aospa_dir or not vendor_aospa_dir.is_dir():
        return default_mk

    candidates = [
        "target/product/aospa-target.mk",
        "target/product/common.mk",
        "config/common_full_phone.mk",
        "config/common.mk",
    ]
    for rel in candidates:
        if (vendor_aospa_dir / rel).is_file():
            return f"vendor/aospa/{rel}"

    # Fallback: search for any *.mk under target/product/
    tp_dir = vendor_aospa_dir / "target" / "product"
    if tp_dir.is_dir():
        mks = sorted(tp_dir.glob("*.mk"))
        if mks:
            return f"vendor/aospa/target/product/{mks[0].name}"
    return default_mk


def detect_qcom_common_paths(qcom_common_dir: Path | None) -> List[str]:
    """List top-level subsystems provided by Project-PenguinOS/device_qcom_common."""
    if not qcom_common_dir or not qcom_common_dir.is_dir():
        return []
    return sorted(
        p.name for p in qcom_common_dir.iterdir()
        if not p.name.startswith(".") and (p.is_dir() or p.suffix == ".mk")
    )


def adapt_device_psyche(device_dir: Path, aospa_target_mk: str, changes: List[str]) -> None:
    """Convert device/xiaomi/psyche from LineageOS product naming to AOSPA/PenguinOS."""
    lineage_mk = device_dir / "lineage_psyche.mk"
    aospa_mk = device_dir / "aospa_psyche.mk"

    if lineage_mk.is_file() and not aospa_mk.is_file():
        shutil.move(str(lineage_mk), str(aospa_mk))
        changes.append("Renamed `lineage_psyche.mk` -> `aospa_psyche.mk`")
    elif not aospa_mk.is_file():
        # Create a clean skeleton if upstream uses a different product mk name
        other_mks = [p for p in device_dir.glob("*_psyche.mk") if p.name != "aospa_psyche.mk"]
        if other_mks:
            shutil.copy2(str(other_mks[0]), str(aospa_mk))
            changes.append(f"Copied `{other_mks[0].name}` -> `aospa_psyche.mk`")
        else:
            aospa_mk.write_text(
                f"$(call inherit-product, device/xiaomi/psyche/device.mk)\n"
                f"$(call inherit-product, {aospa_target_mk})\n\n"
                f"PRODUCT_NAME := aospa_psyche\n"
                f"PRODUCT_DEVICE := psyche\n"
                f"PRODUCT_BRAND := Xiaomi\n"
                f"PRODUCT_MODEL := 2112123AC\n"
                f"PRODUCT_MANUFACTURER := Xiaomi\n",
                encoding="utf-8",
            )
            changes.append("Created new `aospa_psyche.mk` skeleton")

    if aospa_mk.is_file():
        text = aospa_mk.read_text(encoding="utf-8", errors="ignore")
        orig = text
        text = re.sub(
            r"\$\(call\s+inherit-product,\s*vendor/lineage/config/[^)]+\)",
            f"$(call inherit-product, {aospa_target_mk})",
            text,
        )
        text = re.sub(r"PRODUCT_NAME\s*:=\s*\S+", "PRODUCT_NAME := aospa_psyche", text)
        text = re.sub(r"TARGET_BOOT_ANIMATION_RES\s*:=\s*\S+", "# TARGET_BOOT_ANIMATION_RES handled by PenguinOS", text)
        if text != orig:
            aospa_mk.write_text(text, encoding="utf-8")
            changes.append(f"Updated `aospa_psyche.mk` to inherit `{aospa_target_mk}` and set `PRODUCT_NAME := aospa_psyche`")

    android_products = device_dir / "AndroidProducts.mk"
    if android_products.is_file():
        text = android_products.read_text(encoding="utf-8", errors="ignore")
        orig = text
        text = re.sub(r"\b[a-zA-Z0-9_-]+_psyche\.mk\b", "aospa_psyche.mk", text)
        text = re.sub(r"\b[a-zA-Z0-9_-]+_psyche-(user|userdebug|eng)\b", r"aospa_psyche-\1", text)
        if text != orig:
            android_products.write_text(text, encoding="utf-8")
            changes.append("Updated `AndroidProducts.mk` to expose `aospa_psyche.mk` and `aospa_psyche-*` lunch combos")

    # Rename lineage.dependencies if present so Soong/breakfast doesn't misread it
    deps_file = device_dir / "lineage.dependencies"
    if deps_file.is_file():
        backup = device_dir / "lineage.dependencies.orig"
        shutil.move(str(deps_file), str(backup))
        changes.append("Archived `lineage.dependencies` -> `lineage.dependencies.orig` (PenguinOS uses local_manifests / aospa.dependencies)")


def adapt_common_tree(common_dir: Path, changes: List[str]) -> None:
    """Apply safe, high-confidence LineageOS -> AOSPA adaptations in sm8250-common."""
    if not common_dir.is_dir():
        return

    deps_file = common_dir / "lineage.dependencies"
    if deps_file.is_file():
        shutil.move(str(deps_file), str(common_dir / "lineage.dependencies.orig"))
        changes.append("Archived `sm8250-common/lineage.dependencies` -> `lineage.dependencies.orig`")

    for mk in sorted(common_dir.rglob("*.mk")):
        text = mk.read_text(encoding="utf-8", errors="ignore")
        orig = text
        # Comment out direct LineageOS sepolicy includes if they don't exist in PenguinOS
        text = re.sub(
            r"^(include\s+device/lineage/sepolicy/.*)$",
            r"# [ADAPTER-CHECK] \1",
            text,
            flags=re.MULTILINE,
        )
        # Swap LineageOS QCOM common sepolicy include warning marker
        text = re.sub(
            r"^(include\s+vendor/lineage/config/.*)$",
            r"# [ADAPTER-CHECK] \1",
            text,
            flags=re.MULTILINE,
        )
        if text != orig:
            mk.write_text(text, encoding="utf-8")
            rel = mk.relative_to(common_dir)
            changes.append(f"Guarded LineageOS-only include in `sm8250-common/{rel}` with `# [ADAPTER-CHECK]`")


def scan_tree(root: Path, label: str) -> dict[str, List[str]]:
    findings: dict[str, List[str]] = {name: [] for name, _ in AUDIT_PATTERNS}
    if not root.is_dir():
        return findings

    for path in sorted(root.rglob("*")):
        if not path.is_file() or ".git" in path.parts:
            continue
        if path.suffix not in SCAN_EXTENSIONS and path.name not in {"lineage.dependencies", "Android.mk", "Android.bp"}:
            continue
        rel = f"{label}/{path.relative_to(root)}"
        try:
            lines = path.read_text(encoding="utf-8", errors="ignore").splitlines()
        except OSError:
            continue
        for idx, line in enumerate(lines, start=1):
            for name, pat in AUDIT_PATTERNS:
                if pat.search(line):
                    if len(findings[name]) < 40:
                        findings[name].append(f"`{rel}:{idx}` — `{line.strip()[:120]}`")
    return findings


def write_local_manifest(
    out_xml: Path,
    device_repo: str,
    device_branch: str,
    common_repo: str,
    common_branch: str,
    vendor_psyche_repo: str,
    vendor_psyche_branch: str,
    vendor_common_repo: str,
    vendor_common_branch: str,
    kernel_repo: str,
    kernel_branch: str,
    hw_xiaomi_repo: str,
    hw_xiaomi_branch: str,
) -> None:
    manifest = ET.Element("manifest")
    ET.SubElement(manifest, "remote", {"name": "github-psyche", "fetch": "https://github.com/"})

    projects = [
        ("device/xiaomi/psyche", device_repo, device_branch),
        ("device/xiaomi/sm8250-common", common_repo, common_branch),
        ("vendor/xiaomi/psyche", vendor_psyche_repo, vendor_psyche_branch),
        ("vendor/xiaomi/sm8250-common", vendor_common_repo, vendor_common_branch),
        ("kernel/xiaomi/sm8250", kernel_repo, kernel_branch),
        ("hardware/xiaomi", hw_xiaomi_repo, hw_xiaomi_branch),
    ]
    for path, name, rev in projects:
        clean_name = name.replace("https://github.com/", "").rstrip("/").removesuffix(".git")
        ET.SubElement(
            manifest,
            "project",
            {"path": path, "name": clean_name, "remote": "github-psyche", "revision": rev},
        )

    ET.indent(manifest, space="  ")
    xml_bytes = ET.tostring(manifest, encoding="utf-8", xml_declaration=True)
    out_xml.parent.mkdir(parents=True, exist_ok=True)
    out_xml.write_bytes(xml_bytes + b"\n")


def write_audit_report(
    out_md: Path,
    aospa_target_mk: str,
    qcom_subsystems: List[str],
    changes: List[str],
    psyche_findings: dict[str, List[str]],
    common_findings: dict[str, List[str]],
) -> None:
    lines: List[str] = [
        "# PenguinOS (`celerity` / Android 17) Adaptation Audit — Xiaomi 12X (`psyche`)",
        "",
        "## 1. Live PenguinOS Inspection",
        f"- **Detected AOSPA product makefile:** `{aospa_target_mk}`",
        f"- **Lunch target expected by `./rom-build.sh psyche`:** `aospa_psyche-<build_type>`",
        f"- **`device_qcom_common` subsystems detected ({len(qcom_subsystems)}):** "
        + (", ".join(f"`{s}`" for s in qcom_subsystems[:20]) if qcom_subsystems else "_Not cloned in this run_"),
        "",
        "## 2. Automated Changes Applied",
    ]
    if changes:
        lines.extend(f"- {c}" for c in changes)
    else:
        lines.append("- No files required automatic edits.")

    lines.extend(["", "## 3. Manual Bring-Up Review Checklist"])
    for category, _ in AUDIT_PATTERNS:
        combined = psyche_findings.get(category, []) + common_findings.get(category, [])
        lines.append(f"### {category} ({len(combined)} match{'es' if len(combined) != 1 else ''})")
        if not combined:
            lines.append("- None detected.")
        else:
            for item in combined[:25]:
                lines.append(f"- {item}")
            if len(combined) > 25:
                lines.append(f"- _...and {len(combined) - 25} more matches._")
        lines.append("")

    out_md.parent.mkdir(parents=True, exist_ok=True)
    out_md.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Adapt LineageOS psyche trees for Project-PenguinOS (AOSPA celerity).")
    parser.add_argument("--device-dir", type=Path, required=True)
    parser.add_argument("--common-dir", type=Path, required=True)
    parser.add_argument("--vendor-aospa-dir", type=Path, default=None)
    parser.add_argument("--qcom-common-dir", type=Path, default=None)
    parser.add_argument("--out-manifest", type=Path, required=True)
    parser.add_argument("--out-report", type=Path, required=True)
    parser.add_argument("--device-repo", default="xiaomi-psyche-dev/android_device_xiaomi_psyche")
    parser.add_argument("--device-branch", default="celerity")
    parser.add_argument("--common-repo", default="xiaomi-psyche-dev/android_device_xiaomi_sm8250-common")
    parser.add_argument("--common-branch", default="celerity")
    parser.add_argument("--vendor-psyche-repo", default="Rocky7842/proprietary_vendor_xiaomi_psyche")
    parser.add_argument("--vendor-psyche-branch", default="lineage-24.0")
    parser.add_argument("--vendor-common-repo", default="xiaomi-psyche-dev/proprietary_vendor_xiaomi_sm8250-common")
    parser.add_argument("--vendor-common-branch", default="HEAD")
    parser.add_argument("--kernel-repo", default="xiaomi-psyche-dev/android_kernel_xiaomi_sm8250")
    parser.add_argument("--kernel-branch", default="HEAD")
    parser.add_argument("--hw-xiaomi-repo", default="xiaomi-psyche-dev/android_hardware_xiaomi")
    parser.add_argument("--hw-xiaomi-branch", default="HEAD")
    args = parser.parse_args()

    aospa_target_mk = detect_aospa_target_mk(args.vendor_aospa_dir)
    qcom_subsystems = detect_qcom_common_paths(args.qcom_common_dir)

    changes: List[str] = []
    adapt_device_psyche(args.device_dir, aospa_target_mk, changes)
    adapt_common_tree(args.common_dir, changes)

    psyche_findings = scan_tree(args.device_dir, "device/xiaomi/psyche")
    common_findings = scan_tree(args.common_dir, "device/xiaomi/sm8250-common")

    write_local_manifest(
        out_xml=args.out_manifest,
        device_repo=args.device_repo,
        device_branch=args.device_branch,
        common_repo=args.common_repo,
        common_branch=args.common_branch,
        vendor_psyche_repo=args.vendor_psyche_repo,
        vendor_psyche_branch=args.vendor_psyche_branch,
        vendor_common_repo=args.vendor_common_repo,
        vendor_common_branch=args.vendor_common_branch,
        kernel_repo=args.kernel_repo,
        kernel_branch=args.kernel_branch,
        hw_xiaomi_repo=args.hw_xiaomi_repo,
        hw_xiaomi_branch=args.hw_xiaomi_branch,
    )
    write_audit_report(
        out_md=args.out_report,
        aospa_target_mk=aospa_target_mk,
        qcom_subsystems=qcom_subsystems,
        changes=changes,
        psyche_findings=psyche_findings,
        common_findings=common_findings,
    )
    print(f"Done. Target makefile: {aospa_target_mk}. Changes: {len(changes)}. Report: {args.out_report}")


if __name__ == "__main__":
    main()
