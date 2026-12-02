#!/usr/bin/env bash
# Optional out-of-tree patcher for PenguinOS psyche bring-up.
# Place git format-patch files under:
#   patches/<project_relative_path>/0001-description.patch
# Example:
#   patches/frameworks/base/0001-fod-fix.patch

PATCH_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROM_ROOT="${ANDROID_BUILD_TOP:-$(pwd)}"

if [ ! -d "$PATCH_ROOT" ]; then
    return 0 2>/dev/null || exit 0
fi

find "$PATCH_ROOT" -type f -name '*.patch' | sort | while read -r patch_file; do
    rel_dir="$(dirname "${patch_file#"$PATCH_ROOT/"}")"
    target_dir="$ROM_ROOT/$rel_dir"
    if [ ! -d "$target_dir/.git" ]; then
        echo "[psyche-patches] Skipping $rel_dir (not a git repo in $target_dir)"
        continue
    fi
    if git -C "$target_dir" apply --reverse --check "$patch_file" >/dev/null 2>&1; then
        echo "[psyche-patches] Already applied: ${patch_file#"$PATCH_ROOT/"}"
    else
        echo "[psyche-patches] Applying: ${patch_file#"$PATCH_ROOT/"}"
        git -C "$target_dir" am --3way "$patch_file" || {
            git -C "$target_dir" am --abort >/dev/null 2>&1 || true
            echo "[psyche-patches] FAILED to apply ${patch_file#"$PATCH_ROOT/"}"
        }
    fi
done
