#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
SDK_URL="https://github.com/rexglue/rexglue-sdk.git"
SDK_REF="v0.13.1"
DEST="${1:-$ROOT/.work/rexglue-sdk}"
PATCH_FILE="$ROOT/patches/rexglue/0001-cmake-android-arm64-platform.patch"

if [[ -e "$DEST" ]]; then
  echo "ERROR: destination already exists: $DEST" >&2
  echo "Remove it explicitly or pass a new destination path." >&2
  exit 2
fi

mkdir -p "$(dirname -- "$DEST")"
git clone --depth 1 --shallow-submodules --branch "$SDK_REF" --recurse-submodules "$SDK_URL" "$DEST"

git -C "$DEST" apply --check "$PATCH_FILE"
git -C "$DEST" apply "$PATCH_FILE"

git -C "$DEST" apply --check "$ROOT/patches/rexglue/0002-bionic-system-libraries.patch"
git -C "$DEST" apply "$ROOT/patches/rexglue/0002-bionic-system-libraries.patch"
git -C "$DEST" apply --check "$ROOT/patches/rexglue/0003-android-aarch64-fibers.patch"
git -C "$DEST" apply "$ROOT/patches/rexglue/0003-android-aarch64-fibers.patch"
git -C "$DEST" apply --check "$ROOT/patches/rexglue/0004-android-vulkan-surface.patch"
git -C "$DEST" apply "$ROOT/patches/rexglue/0004-android-vulkan-surface.patch"
git -C "$DEST" apply --check "$ROOT/patches/rexglue/0005-android-library-path.patch"
git -C "$DEST" apply "$ROOT/patches/rexglue/0005-android-library-path.patch"
git -C "$DEST" apply --check "$ROOT/patches/rexglue/0006-sdl-android-backends.patch"
git -C "$DEST" apply "$ROOT/patches/rexglue/0006-sdl-android-backends.patch"

grep -q 'set(REX_PLATFORM "android-arm64")' "$DEST/CMakeLists.txt"
grep -q 'VK_USE_PLATFORM_ANDROID_KHR' "$DEST/src/gpu/xenos/host/vulkan/api.h"
grep -q 'elseif (ANDROID)' "$DEST/src/base/CMakeLists.txt"
grep -q 'fiber_android.cpp' "$DEST/src/base/CMakeLists.txt"
grep -q 'REX_PLATFORM_LINUX && !REX_PLATFORM_ANDROID' "$DEST/src/base/threading_posix.cpp"
grep -q 'kAndroidNativeWindow' "$DEST/src/gpu/xenos/host/surface.h"
grep -q 'vkCreateAndroidSurfaceKHR' "$DEST/src/gpu/xenos/host/vulkan/vulkan_presenter.cpp"
grep -q 'SDL_PROP_WINDOW_ANDROID_WINDOW_POINTER' "$DEST/src/ui/sdl3/sdl3_ui_driver.cpp"
grep -q 'defined(__ANDROID__)' "$DEST/src/base/platform/file_posix.cpp"
grep -q 'UNIX AND NOT APPLE AND NOT ANDROID' "$DEST/thirdparty/CMakeLists.txt"

echo "Prepared ReXGlue $SDK_REF with Android ARM64, Bionic, fiber, Vulkan surface, library path and SDL backend patches."
echo "Source: $DEST"
echo "This preparation step does not prove the full SDK builds for Android; run the Android runtime workflow to verify it."
