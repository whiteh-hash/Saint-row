#!/usr/bin/env python3
"""Apply the pinned Android adaptations to a clean ReXGlue v0.13.1 checkout."""

from pathlib import Path
import subprocess
import sys

if len(sys.argv) != 2:
    raise SystemExit("usage: apply_rexglue_android.py PATH_TO_REXGLUE")

root = Path(sys.argv[1]).resolve()
repo = Path(__file__).resolve().parent.parent
cmake = root / "CMakeLists.txt"
text = cmake.read_text(encoding="utf-8")

old_platform = "elseif (UNIX AND NOT APPLE)\n"
new_platform = """elseif (ANDROID)
  if (CMAKE_ANDROID_ARCH_ABI STREQUAL "arm64-v8a"
      OR REX_TARGET_PROCESSOR MATCHES "aarch64|ARM64|arm64")
    set(REX_PLATFORM "android-arm64")
  else ()
    message(FATAL_ERROR "ReXGlue Android builds currently require arm64-v8a (got ${CMAKE_ANDROID_ARCH_ABI})")
  endif ()
elseif (UNIX AND NOT APPLE)
"""
if text.count(old_platform) != 1:
    raise SystemExit("Expected exactly one top-level UNIX platform branch; SDK source differs from v0.13.1")
text = text.replace(old_platform, new_platform, 1)

old_error = 'message(FATAL_ERROR "Unsupported platform. ReXGlue supports Windows, Linux, and macOS only.")'
new_error = 'message(FATAL_ERROR "Unsupported platform. ReXGlue Android port currently targets arm64-v8a; other supported platforms are Windows, Linux, and macOS.")'
if text.count(old_error) != 1:
    raise SystemExit("Expected the upstream unsupported-platform diagnostic exactly once")
text = text.replace(old_error, new_error, 1)
cmake.write_text(text, encoding="utf-8")

for patch_name in (
    "0002-bionic-system-libraries.patch",
    "0003-android-aarch64-fibers.patch",
    "0004-android-vulkan-surface.patch",
    "0005-android-library-path.patch",
    "0006-sdl-android-backends.patch",
):
    patch = repo / "patches" / "rexglue" / patch_name
    subprocess.run(["git", "-C", str(root), "apply", "--check", str(patch)], check=True)
    subprocess.run(["git", "-C", str(root), "apply", str(patch)], check=True)

checks = {
    root / "CMakeLists.txt": 'set(REX_PLATFORM "android-arm64")',
    root / "src/base/CMakeLists.txt": "fiber_android.cpp",
    root / "src/base/threading_posix.cpp": "REX_PLATFORM_LINUX && !REX_PLATFORM_ANDROID",
    root / "src/gpu/xenos/host/surface.h": "kAndroidNativeWindow",
    root / "src/gpu/xenos/host/vulkan/vulkan_presenter.cpp": "vkCreateAndroidSurfaceKHR",
    root / "src/ui/sdl3/sdl3_ui_driver.cpp": "SDL_PROP_WINDOW_ANDROID_WINDOW_POINTER",
    root / "src/base/platform/file_posix.cpp": "defined(__ANDROID__)",
    root / "thirdparty/CMakeLists.txt": "UNIX AND NOT APPLE AND NOT ANDROID",
}
for path, needle in checks.items():
    if needle not in path.read_text(encoding="utf-8"):
        raise SystemExit(f"Android patch verification failed: {path.relative_to(root)} lacks {needle!r}")

print("Applied and verified the six Android ARM64 adaptations on ReXGlue.")
