package dev.whiteh.sr3freeroam;

import org.libsdl.app.SDLActivity;

/**
 * Gate A host smoke test: boots SDL3, lists input/audio providers, creates a
 * Vulkan Android surface and shuts down cleanly — all without game data.
 * Filter logcat with:  adb logcat -s SR3SMOKE SDL
 */
public class SmokeActivity extends SDLActivity {
    @Override
    protected String[] getLibraries() {
        return new String[] {
            "SDL3",
            "smoke"
        };
    }
}
