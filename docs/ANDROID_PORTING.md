# Android porting investigation

## Target

An unofficial Android adaptation of **Saints Row: The Third (Xbox 360)** focused on Steelport free roam. Campaign progression, story missions, co-op and DLC are not initial deliverables. The game executable and data must come from the user's own legally obtained copy; no proprietary game files belong in this repository.

## Verified technical findings

- The upstream [SaintsRow3iOS](https://github.com/ibuhs/SaintsRow3iOS) project statically recompiles the Xbox 360 PowerPC executable with ReXGlue into native ARM64 C++.
- Its host is not a complete Android-ready app. It contains an iOS UIKit/Objective-C++ shell, iOS-specific audio, touch UI and build configuration.
- The iOS project can select the ReXGlue Xenos Vulkan renderer as an alternative to its Metal renderer. Its documented build links `rexgpu-xenos-vulkan`; MoltenVK supplies Vulkan on iOS.
- ReXGlue 0.13.1 already has Android-specific platform flags, Android Vulkan surface declarations (`VK_KHR_android_surface`), Android Vulkan loader name (`libvulkan.so`) and Android shared-memory/threading code.
- Android's Bionic libc provides pthread and realtime APIs directly; it has no separate `libpthread` or `librt`. ReXGlue's POSIX base target linked those Linux libraries unconditionally, so a patch adds an Android-specific link branch that keeps `libdl` only.
- Bionic does not provide the `ucontext` functions used by ReXGlue's POSIX fiber implementation. An Android/AArch64 fiber backend now saves and restores the callee-saved register frame directly; the Linux robust-mutex recovery path is disabled on Android.
- The SDK already loads and declares `VK_KHR_android_surface`, but the UI/native-window bridge and Vulkan presenter lacked Android surface creation. A patch now carries SDL's `ANativeWindow` pointer through `NativeWindow` and calls `vkCreateAndroidSurfaceKHR`.
- ReXGlue's base target requires Iconv. Bionic's `iconv_open`, `iconv` and `iconv_close` were introduced in Android API 28, so the initial Android build target is API 28 rather than API 26.
- **Important blocker identified in source:** ReXGlue 0.13.1's top-level CMake platform detection still rejects Android and reports that only Windows, Linux and macOS are supported. Android support in individual source files is therefore not proof that the SDK currently builds as an Android target.
- SDL3 is already configured as a shared library in ReXGlue, but the upstream third-party CMake file also enabled desktop Linux X11, Wayland, ALSA, PulseAudio and PipeWire backends on Android. A patch now excludes Android from that desktop-only backend block, leaving SDL's Android providers available.
- The iOS host requires replacement/adaptation of its UIKit lifecycle, input overlay, audio driver, storage paths and packaging. The game-specific PowerPC manifest and game fixes are separate from that host layer.
- The upstream SaintsRow3iOS repository does not show a published release, and its project-specific reuse terms need review before any of its host code is copied. ReXGlue itself identifies its SDK under BSD-3-Clause.

## Porting route

1. Pin and audit the exact ReXGlue revision and the SaintsRow3iOS source revision. Check upstream licenses before copying or modifying any project-specific files.
2. Build ReXGlue's ARM64 Android runtime with the Android NDK. Apply the platform detection/output naming patch and the Bionic library-link patch, then resolve every Android compile/link failure; do not assume the existing Android macros are sufficient.
3. Build a minimal Android host around the existing title runtime and SDL3/Android activity lifecycle. Use the existing Xenos Vulkan backend and Android surface path; do not introduce a second renderer prematurely.
4. Replace iOS-only audio with an Android audio driver, and adapt touch/gamepad input and app pause/resume.
5. Stage the user's own verified game image privately, run ReXGlue code generation, and verify that the translated executable links against the Android runtime.
6. Reach a repeatable free-roam entry point. Determine whether a clean save or a controlled in-game script can bypass campaign missions without breaking world initialization.
7. Produce one debug APK and inspect logs/artifacts. Only then test on the Galaxy S20 FE (Snapdragon 865 / Adreno 650).

## First engineering gate

**Gate A — Android runtime compiles for arm64-v8a and creates a Vulkan surface.**

This gate does not claim the game boots. It isolates the platform port before adding proprietary game data or attempting a full game build.

A pinned preparation script and six focused patches are in `scripts/prepare_rexglue_android.sh` and `patches/rexglue/`: Android target detection, Bionic library linkage, AArch64 fibers, SDL-to-Vulkan surface creation, native library path resolution, and SDL backend selection.

**Build status (compile/link half of Gate A: verified).** The pinned ReXGlue v0.13.1 source with these patches builds cleanly for `arm64-v8a` with NDK r29 (29.0.14206865), API 28 and shared libc++. The build produced 17 shared and 18 static ARM64 Android-28 artifacts in `out/android-arm64/`, including `librexgpu-xenos-vulkan.so` (contains `VK_KHR_android_surface` and `vkCreateAndroidSurfaceKHR`; the loader is opened at runtime from `libvulkan.so`), the three SDL3 provider modules (`rexhid-sdl3`, `rexapu-sdl3`, `rexui-sdl3`), and `librexbase.so` linking `libdl` only (no `libpthread`/`librt`). Reaching a green build required five fixes that are now part of `apply_rexglue_android.py`:

- `[[maybe_unused]]` for the Android shared-memory parameters in `memory_posix.cpp` that the ASharedMemory path ignores.
- The maintained threading backend now uses `rex::string::CopyTruncating` (plus its `<rex/string/text.h>` include), renames a shadowed `lock`, and fixes `SetCurrentThreadName` to use `g_current_thread`.
- `perf/counter.cpp` compiles unconditionally: `core_settings.h` and `init.cpp` reference `GetPerfSettings()` even with `REXGLUE_ENABLE_PERF_COUNTERS=OFF`, so that option previously broke linking on every platform.
- Bionic declares `renameat2` only from API 30, so Android uses the portable no-replace move fallback.
- The `Surface` `TypeIndex`/`TypeFlags` extension now adds `kTypeIndexAndroidNativeWindow`/`kTypeFlagAndroidNativeWindow` without renaming upstream `kTypeIndexCAMetalLayer` (the previous edit broke the `kTypeFlagCAMetalLayer` initializer).

The Vulkan-surface half of the gate still needs the SDL3 Android activity and a host smoke test on real hardware; the symbol and extension code paths are present in the built provider. The SDL3 activity and smoke test now exist in `host/android` and build a debug APK in CI (`sr3-freeroam-smoke-apk` artifact) — running it on the target phone with `adb logcat -s SR3SMOKE SDL` completes that half of the gate.

Free-roam staging and weight reduction: `scripts/build_freeroam_manifest.py` + `scripts/freeroam_rules.json` classify a privately staged packages directory into excluded (missions/story), keep, and review buckets and measure the staging weight; see docs/FREE_ROAM_PACKAGING.md for the policy and the verification checklist.

## Known unknowns

- Whether all ReXGlue 0.13.1 dependencies and SDL3 components build cleanly with the Android NDK. (Resolved: they do with the pinned patches; see the Gate A build status above.)
- Whether the existing Vulkan Xenos backend is complete on Android or needs platform-specific fixes.
- Which Android audio backend and lifecycle integration are least invasive.
- Whether the open-world state can be entered reliably without running story missions.
- Actual performance, memory use, driver stability and thermal behavior on the target phone.

No APK has been built or tested at this stage.
