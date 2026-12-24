# Free-roam packaging and weight reduction

Story missions, co-op and DLC are outside the scope of this port
(docs/ANDROID_PORTING.md). This document defines how the privately staged
game copy is trimmed to the free-roam set, and how the resulting weight is
measured and reduced further.

## Policy

| Bucket | Meaning | Default action |
| --- | --- | --- |
| `excluded` | Matches a mission/story/cutscene rule | Dropped from staging |
| `keep` | Free-roam-critical (world, structure, audio, UI, ...) | Staged |
| `review` | Matched no rule | **Kept** until verified |

The review bucket exists because package registration provides world assets
and runtime state (docs/ANDROID_HOST.md): skipping an unknown package can
break world initialization, so nothing is dropped without verification.

## Tool

`scripts/build_freeroam_manifest.py` classifies a staged packages directory
(read-only) using the ordered rules in `scripts/freeroam_rules.json`, where
the first matching pattern wins and the most specific patterns come first.

```sh
python3 scripts/build_freeroam_manifest.py \
  --packages-dir /path/to/privately/staged/packages \
  --out-dir /path/to/output \
  --name steelport
```

Outputs:

- `steelport_manifest.json` — the machine-readable contract the staging /
  code-generation step consumes (`keep`, `excluded`, `review` lists with
  sizes, plus the rules digest so a manifest can be tied to the rules that
  produced it).
- `steelport_report.md` — the weight analysis: per-bucket totals, the
  estimated staging weight without missions, and the review list to verify.

`--strict` exits non-zero while the review bucket is non-empty, which is
useful in CI-style re-checks after updating the rules.

## Verification before booting the free-roam image

1. Confirm the excluded list contains only mission/story content on your
   game revision — package naming differs between revisions and patches.
2. Boot title initialization with the manifest staged; watch the logs for
   missing-package errors and move any offender back to `keep`.
3. Do not reuse a campaign save that references dropped packages; reach the
   free-roam entry point through a controlled save as planned in
   docs/ANDROID_PORTING.md step 6.

Archive formats compress and dedupe content, so raw byte savings are an
upper bound; verify the on-device image size after staging.

## Host smoke test APK

The SDL3 Android host activity and the Gate A smoke test live in
`host/android` (no game data involved):

```sh
# 1. stage the native libraries from a built runtime tree
NDK=/opt/android-ndk-r29 host/android/build_libsmoke.sh \
  .work/rexglue-sdk/out/android-arm64 .work/rexglue-sdk

# 2. assemble the debug APK (needs JDK 17+ and the Android SDK)
cd host/android && ./gradlew assembleDebug

# 3. install and run; watch the gate verdict
adb install -r app/build/outputs/apk/debug/app-debug.apk
adb logcat -s SR3SMOKE SDL
```

`SR3SMOKE: PASS Vulkan Android surface created` followed by
`SR3SMOKE: PASS clean shutdown after Vulkan surface test` completes the
Vulkan-surface half of Gate A on real hardware.

## Size budget of the runtime build

Gate A built artifacts (Release, arm64-v8a, API 28, NDK r29):

- Unstripped runtime tree: ~415 MB (all `.so` carry debug info).
- Stripped runtime tree: ~107 MB (`llvm-strip --strip-debug`).
- Largest items: the `rexglue` executable ~70 MB, `librexgpu-xenos-vulkan.so`
  ~52 MB, `librexbase.so` ~32 MB, `librexkernel.so` ~30 MB (unstripped).
- The smoke APK is ~18 MB (libSDL3 ~8.5 MB, libc++_shared ~9.3 MB, the smoke
  lib itself ~12 KB — built with `-Oz`).

Further weight work, in order of expected impact:

1. Strip in CI packaging (upload stripped artifacts, keep unstripped only
   for debugging).
2. Build the runtime with `-Oz` instead of `-O3` for the device image; the
   recompiler hot paths should stay at `-O3` until profiled.
3. The package manifest above, which removes mission content before it ever
   reaches the device.
