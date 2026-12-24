# Android host design

## Runtime contract

The ReXGlue SDK already builds three SDL3 provider modules:
- `rexhid-sdl3` for touch/gamepad input events exposed by SDL3.
- `rexapu-sdl3` for audio output through SDL3.
- `rexui-sdl3` for window, display and UI integration through SDL3.

The game host can derive from `rex::app::TitleApp`. Its lifecycle is:
1. Construct `TitleApp` with the generated PPC image configuration.
2. Call `Init(CLIArgList)`.
3. Call `LaunchTitle()`.
4. Pump `RunFrame()` until shutdown is requested.
5. Call `Shutdown()`.

The upstream iOS host confirms the title entry sequence and uses `--gpu.driver=vulkan`, `--apu.driver=remoteio`, `--hid.shared_pads=true` and `--kernel.headless=true`. Android should use the SDK's SDL3 audio module instead of the iOS RemoteIO driver, and should not use UIKit or Metal.

## Android-specific implementation

- Package an SDL3 Android activity and native library for `arm64-v8a`. SDL3's `SDLActivity` loads the native library and calls the `SDL_main` entry point; include `SDL3/SDL_main.h` so the ReXGlue title-entry macro maps `main` to SDL's Android entry symbol.
- Use SDL3's Android lifecycle and event pump; forward pause/resume and surface recreation rather than keeping a stale Vulkan surface.
- Select `--gpu.driver=vulkan` and let the Xenos Vulkan provider create the Android surface.
- Select `--apu.driver=sdl3` and `--hid.driver=sdl3` (confirm exact driver setting names against the generated runtime settings before shipping).
- Keep a native SDL/ImGui touch overlay for movement, camera, actions and vehicle controls; retain gamepad support.
- Resolve the native runtime library directory with `dladdr`, not `/proc/self/exe` (Android points that symlink at `app_process64`). Store the game image, title update, save data, shader cache and settings in app-private storage. Never commit them.
- Force landscape for the initial free-roam build. Do not add a story launcher or mission browser.

## Free-roam scope

The initial Android host should launch a known-good free-roam save/state, not implement the campaign UI. The exact save format and mission-bypass point must be verified against the user's own game revision. Do not skip title initialization or package registration: those provide world assets and runtime state.

## Source reuse and licensing

The iOS project is useful as an architectural reference, but it has no root LICENSE file granting blanket reuse of its host implementation. Its README only identifies licenses for selected third-party patches/templates and mirrored headers. This project will implement its Android host independently and retain the upstream SDK's own license notices. Do not copy iOS host source files wholesale.

## Host gate

After the Android SDK build is green, create the SDL3 Android activity and a host smoke test that opens a Vulkan surface, enumerates SDL input/audio providers, and shuts down cleanly without game data. Only after that gate should the private title image and generated game code be integrated.

Status: the SDL3 activity (`SmokeActivity`) and the smoke test (`app/src/main/jni/smoke.cpp`) live in `host/android`; the debug APK builds locally and in CI, and the on-device run (`adb logcat -s SR3SMOKE SDL`) is the remaining step. See docs/FREE_ROAM_PACKAGING.md for the build commands and the size budget.
