#!/usr/bin/env bash
# Builds libsmoke.so (arm64-v8a) for the free-roam host smoke test against a
# prebuilt ReXGlue Android runtime tree, and stages every shared library the
# APK needs into app/src/main/jniLibs/arm64-v8a.
#
# Usage:
#   ./build_libsmoke.sh <rexglue-out-dir> <rexglue-sdk-source-root>
#     <rexglue-out-dir>         e.g. .work/rexglue-sdk/out/android-arm64
#                               (must contain libSDL3.so)
#     <rexglue-sdk-source-root> e.g. .work/rexglue-sdk
#                               (provides thirdparty/sdl3/include headers)
#
# Environment:
#   NDK  path to the Android NDK (r29 pinned by the project workflows)
#   API  target Android API level (default 28, matches the runtime build)

set -euo pipefail

OUT_DIR="${1:?usage: build_libsmoke.sh <rexglue-out-dir> <rexglue-sdk-source-root>}"
SDK_ROOT="${2:?usage: build_libsmoke.sh <rexglue-out-dir> <rexglue-sdk-source-root>}"
NDK="${NDK:?set NDK to the Android NDK root, e.g. /opt/android-ndk-r29}"
API="${API:-28}"

HERE="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
JNILIBS="$HERE/app/src/main/jniLibs/arm64-v8a"
TOOLCHAIN="$NDK/toolchains/llvm/prebuilt/linux-x86_64"

for required in "$OUT_DIR/libSDL3.so" "$SDK_ROOT/thirdparty/sdl3/include/SDL3/SDL.h" \
                "$HERE/app/src/main/jni/smoke.cpp" "$TOOLCHAIN/bin/clang++"; do
  [[ -e "$required" ]] || { echo "missing: $required" >&2; exit 1; }
done

mkdir -p "$JNILIBS"

TARGET="--target=aarch64-none-linux-android$API"
SYSROOT="--sysroot=$TOOLCHAIN/sysroot"

"$TOOLCHAIN/bin/clang++" $TARGET $SYSROOT \
  -DVK_USE_PLATFORM_ANDROID_KHR \
  -I"$SDK_ROOT/thirdparty/sdl3/include" \
  -std=c++20 -stdlib=libc++ \
  -Oz -fPIC -shared \
  -Wall -Wextra -Werror \
  "$HERE/app/src/main/jni/smoke.cpp" \
  -L"$OUT_DIR" -lSDL3 -llog -ldl -lc++_shared \
  -Wl,--no-undefined \
  -o "$JNILIBS/libsmoke.so"

install -m 0644 "$OUT_DIR/libSDL3.so" "$JNILIBS/libSDL3.so"

# libSDL3.so was built with ANDROID_STL=c++_shared, so the runtime libc++ is
# required inside the APK; take the exact one from the NDK the runtime used.
STL="$TOOLCHAIN/sysroot/usr/lib/aarch64-linux-android/libc++_shared.so"
[[ -e "$STL" ]] && install -m 0644 "$STL" "$JNILIBS/libc++_shared.so"

echo "staged jniLibs:"
ls -l "$JNILIBS"
