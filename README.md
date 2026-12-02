# PenguinOS (`celerity` / Android 17) Tree Adapter & Runner for Xiaomi 12X (`psyche`)

Import this repository into GitHub to automatically fetch active LineageOS Xiaomi 12X (`psyche`) / `sm8250-common` trees, adapt them to [Project-PenguinOS](https://github.com/Project-PenguinOS) (AOSPA fork on Android 17 `celerity`), audit QCOM/LineageOS conflicts, generate `.repo/local_manifests/psyche.xml`, and run builds on a self-hosted Linux runner.

## What's Included

- **`.github/workflows/adapt-trees.yml`** *(runs on free `ubuntu-latest` GitHub runners)*:
  - Shallow-clones [`Project-PenguinOS/manifest`](https://github.com/Project-PenguinOS/manifest), [`Project-PenguinOS/android_vendor_aospa`](https://github.com/Project-PenguinOS/android_vendor_aospa), and [`Project-PenguinOS/device_qcom_common`](https://github.com/Project-PenguinOS/device_qcom_common) (`celerity`) to detect exact live makefile and QCOM paths.
  - Clones upstream `psyche` and `sm8250-common` trees (defaults to [`xiaomi-psyche-dev`](https://github.com/xiaomi-psyche-dev/)).
  - Runs `scripts/adapt_trees.py` to convert `lineage_psyche.mk` -> `aospa_psyche.mk`, update `AndroidProducts.mk` for `lunch aospa_psyche-<build_type>`, swap `vendor/lineage` includes to `vendor/aospa`, generate `local_manifests/psyche.xml`, and emit `AUDIT_REPORT.md` + `adaptation.patch`.
  - Uploads the adapted trees, manifest, patch, and audit report as downloadable artifacts (and optionally pushes adapted branches to your own GitHub repos if `push_to_github` is enabled and `PUSH_TOKEN` is set).
- **`.github/workflows/build-penguinos.yml`** *(runs on a `self-hosted` Linux runner with 400+ GB disk and 32–64 GB RAM)*:
  - Syncs `Project-PenguinOS/manifest -b celerity --git-lfs`, copies `local_manifests/psyche.xml`, and executes `./rom-build.sh psyche`.
- **`scripts/adapt_trees.py`**: Zero-dependency Python 3 adaptation and conflict-audit engine.
- **`local_manifests/psyche.template.xml`**: Reference local manifest using [`xiaomi-psyche-dev`](https://github.com/xiaomi-psyche-dev/) and [`Rocky7842/proprietary_vendor_xiaomi_psyche`](https://github.com/Rocky7842/proprietary_vendor_xiaomi_psyche/activity).
- **`patches/vendorsetup.sh`**: Out-of-tree ROM patch loader (keep PenguinOS framework/FOD `.patch` files cleanly separated from your device tree).

## Quick Start

1. **Create a new GitHub repo** (e.g. `penguinos-psyche-adapter`) and push the contents of this archive to it.
2. *(Optional, for auto-pushing adapted trees)* Create empty repos `android_device_xiaomi_psyche` and `android_device_xiaomi_sm8250-common` under your GitHub account, then add a Personal Access Token (with `repo` scope) as repository secret **`PUSH_TOKEN`**.
3. Open **Actions -> Adapt LineageOS Trees to PenguinOS -> Run workflow**:
   - Leave defaults or override any upstream repo URL / branch.
   - Download the **`adapted-psyche-penguinos`** artifact and read **`AUDIT_REPORT.md`** in the workflow Summary to review any flagged `vendor.lineage.*`, sepolicy, or `device/qcom/common` conflicts.
4. **Building the full ROM**: Free GitHub-hosted runners cannot compile a full Android 17 ROM (see [AOSP hardware requirements](https://source.android.com/docs/setup/start/requirements): 64-bit x86 Linux, 400+ GB disk, 64 GB RAM recommended). Attach a local Linux machine or cloud VPS as a `self-hosted` runner, then trigger **Actions -> Build PenguinOS for psyche (Self-Hosted)**.
