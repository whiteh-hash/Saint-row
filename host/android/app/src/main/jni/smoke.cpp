/*
 * Saints Row: The Third — free-roam Android host smoke test.
 *
 * Gate A second half (docs/ANDROID_HOST.md): open a Vulkan surface, enumerate
 * SDL input/audio providers, and shut down cleanly without any game data.
 * All results go to logcat; filter with:  adb logcat -s SR3SMOKE SDL
 *
 * No proprietary game content is used, read, or referenced here.
 */

#include <SDL3/SDL_main.h>
#include <SDL3/SDL.h>
#include <SDL3/SDL_vulkan.h>

#include <android/log.h>

/* VK_USE_PLATFORM_ANDROID_KHR is defined on the toolchain command line for
 * Android targets, which pulls vkCreateAndroidSurfaceKHR into vulkan.h. */
#include <vulkan/vulkan.h>

#include <dlfcn.h>
#include <stdlib.h>

#define SMOKE_TAG "SR3SMOKE"

static void Verdict(const char* line)
{
    __android_log_print(ANDROID_LOG_INFO, SMOKE_TAG, "%s", line);
    SDL_Log("%s", line);
}

static bool g_surface_created = false;
static bool g_providers_listed = false;

static void LogProviders()
{
    /* Video */
    const char* video_driver = SDL_GetCurrentVideoDriver();
    SDL_Log("video driver: %s", video_driver ? video_driver : "(none)");

    /* Audio drivers and the selected one */
    const int audio_driver_count = SDL_GetNumAudioDrivers();
    for (int i = 0; i < audio_driver_count; ++i) {
        SDL_Log("audio driver[%d]: %s", i, SDL_GetAudioDriver(i));
    }
    const char* audio_driver = SDL_GetCurrentAudioDriver();
    SDL_Log("audio driver in use: %s", audio_driver ? audio_driver : "(none)");

    /* Audio playback devices */
    int playback_count = 0;
    SDL_AudioDeviceID* playback = SDL_GetAudioPlaybackDevices(&playback_count);
    if (playback) {
        for (int i = 0; i < playback_count; ++i) {
            SDL_Log("audio playback[%d]: %s", i, SDL_GetAudioDeviceName(playback[i]));
        }
        SDL_free(playback);
    } else {
        SDL_Log("audio playback enumeration failed: %s", SDL_GetError());
    }

    /* Gamepads */
    int gamepad_count = 0;
    SDL_JoystickID* gamepads = SDL_GetGamepads(&gamepad_count);
    if (gamepads) {
        for (int i = 0; i < gamepad_count; ++i) {
            const char* name = SDL_GetGamepadNameForID(gamepads[i]);
            SDL_Log("gamepad[%d]: %s", i, name ? name : "(unnamed)");
        }
        SDL_free(gamepads);
        if (gamepad_count == 0) {
            SDL_Log("gamepads: none attached (touch overlay covers input for now)");
        }
    } else {
        SDL_Log("gamepad enumeration failed: %s", SDL_GetError());
    }
    g_providers_listed = true;
}

static void LogVulkanDevices(VkInstance instance, PFN_vkEnumeratePhysicalDevices enum_devices,
                             PFN_vkGetPhysicalDeviceProperties get_props)
{
    if (!instance || !enum_devices || !get_props) {
        return;
    }
    uint32_t count = 0;
    if (enum_devices(instance, &count, nullptr) != VK_SUCCESS || count == 0) {
        Verdict("SR3SMOKE: no Vulkan physical devices found");
        return;
    }
    VkPhysicalDevice* devices = static_cast<VkPhysicalDevice*>(
        SDL_malloc(sizeof(VkPhysicalDevice) * count));
    if (!devices) {
        return;
    }
    if (enum_devices(instance, &count, devices) == VK_SUCCESS) {
        for (uint32_t i = 0; i < count; ++i) {
            VkPhysicalDeviceProperties props{};
            get_props(devices[i], &props);
            SDL_Log("vulkan device[%u]: %s (api %u.%u.%u, driver %u.%u.%u)",
                    i, props.deviceName,
                    VK_API_VERSION_MAJOR(props.apiVersion),
                    VK_API_VERSION_MINOR(props.apiVersion),
                    VK_API_VERSION_PATCH(props.apiVersion),
                    VK_API_VERSION_MAJOR(props.driverVersion),
                    VK_API_VERSION_MINOR(props.driverVersion),
                    VK_API_VERSION_PATCH(props.driverVersion));
        }
    }
    SDL_free(devices);
}

int main(int argc, char* argv[])
{
    (void)argc;
    (void)argv;

    Verdict("SR3SMOKE: starting free-roam host smoke test (no game data)");

    /* ---- Phase 1: SDL providers ---- */
    const SDL_InitFlags init_flags = SDL_INIT_VIDEO | SDL_INIT_AUDIO | SDL_INIT_GAMEPAD;
    if (!SDL_Init(init_flags)) {
        Verdict("SR3SMOKE: FAIL SDL_Init");
        SDL_Log("SDL_Init error: %s", SDL_GetError());
        return 1;
    }
    SDL_Log("SDL %d.%d.%d initialized (video+audio+gamepad)",
            SDL_VERSIONNUM_MAJOR(SDL_GetVersion()),
            SDL_VERSIONNUM_MINOR(SDL_GetVersion()),
            SDL_VERSIONNUM_MICRO(SDL_GetVersion()));
    LogProviders();

    /* ---- Phase 2: Vulkan surface (the Gate A half that needs a device) ---- */
    SDL_Window* window = SDL_CreateWindow("SR3 free-roam smoke", 1280, 720,
                                          SDL_WINDOW_VULKAN | SDL_WINDOW_FULLSCREEN |
                                              SDL_WINDOW_RESIZABLE);
    if (!window) {
        Verdict("SR3SMOKE: FAIL SDL_CreateWindow(VULKAN)");
        SDL_Log("SDL_CreateWindow error: %s", SDL_GetError());
        SDL_Quit();
        return 1;
    }

    Uint32 extension_count = 0;
    const char* const* extensions = SDL_Vulkan_GetInstanceExtensions(&extension_count);
    if (!extensions) {
        Verdict("SR3SMOKE: FAIL SDL_Vulkan_GetInstanceExtensions");
        SDL_Log("error: %s", SDL_GetError());
        SDL_DestroyWindow(window);
        SDL_Quit();
        return 1;
    }
    SDL_Log("vulkan instance extensions requested by SDL:");
    for (Uint32 i = 0; i < extension_count; ++i) {
        SDL_Log("  ext[%u]: %s", i, extensions[i]);
    }

    /* The Android Vulkan loader is resolved at runtime, exactly like the
     * ReXGlue Xenos provider resolves kVulkanLoader ("libvulkan.so"). */
    void* loader = dlopen("libvulkan.so", RTLD_NOW | RTLD_LOCAL);
    if (!loader) {
        Verdict("SR3SMOKE: FAIL dlopen(libvulkan.so)");
        SDL_DestroyWindow(window);
        SDL_Quit();
        return 1;
    }
    const auto vk_create_instance = reinterpret_cast<PFN_vkCreateInstance>(
        dlsym(loader, "vkCreateInstance"));
    const auto vk_get_proc = reinterpret_cast<PFN_vkGetInstanceProcAddr>(
        dlsym(loader, "vkGetInstanceProcAddr"));
    const auto vk_enumerate_devices = reinterpret_cast<PFN_vkEnumeratePhysicalDevices>(
        vk_get_proc ? vk_get_proc(VK_NULL_HANDLE, "vkEnumeratePhysicalDevices") : nullptr);
    const auto vk_device_props = reinterpret_cast<PFN_vkGetPhysicalDeviceProperties>(
        vk_get_proc ? vk_get_proc(VK_NULL_HANDLE, "vkGetPhysicalDeviceProperties") : nullptr);
    if (!vk_create_instance || !vk_get_proc) {
        Verdict("SR3SMOKE: FAIL vulkan loader symbols");
        SDL_DestroyWindow(window);
        SDL_Quit();
        return 1;
    }

    VkApplicationInfo app_info{};
    app_info.sType = VK_STRUCTURE_TYPE_APPLICATION_INFO;
    app_info.pApplicationName = "sr3-freeroam-smoke";
    app_info.apiVersion = VK_API_VERSION_1_1;
    VkInstanceCreateInfo instance_info{};
    instance_info.sType = VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO;
    instance_info.pApplicationInfo = &app_info;
    instance_info.enabledExtensionCount = extension_count;
    instance_info.ppEnabledExtensionNames = extensions;

    VkInstance instance = VK_NULL_HANDLE;
    VkResult result = vk_create_instance(&instance_info, nullptr, &instance);
    if (result != VK_SUCCESS || instance == VK_NULL_HANDLE) {
        Verdict("SR3SMOKE: FAIL vkCreateInstance");
        SDL_Log("vkCreateInstance result: %d", static_cast<int>(result));
        SDL_DestroyWindow(window);
        SDL_Quit();
        return 1;
    }
    LogVulkanDevices(instance, vk_enumerate_devices, vk_device_props);

    VkSurfaceKHR surface = VK_NULL_HANDLE;
    if (!SDL_Vulkan_CreateSurface(window, instance, nullptr, &surface)) {
        Verdict("SR3SMOKE: FAIL SDL_Vulkan_CreateSurface");
        SDL_Log("SDL_Vulkan_CreateSurface error: %s", SDL_GetError());
        const auto vk_destroy_instance = reinterpret_cast<PFN_vkDestroyInstance>(
            vk_get_proc(instance, "vkDestroyInstance"));
        if (vk_destroy_instance) {
            vk_destroy_instance(instance, nullptr);
        }
        SDL_DestroyWindow(window);
        SDL_Quit();
        return 1;
    }
    g_surface_created = true;
    Verdict("SR3SMOKE: PASS Vulkan Android surface created");

    /* ---- Phase 3: pump events briefly, then shut down cleanly ---- */
    const Uint64 deadline = SDL_GetTicks() + 30000; /* self-terminating smoke run */
    bool quit_requested = false;
    while (!quit_requested && SDL_GetTicks() < deadline) {
        SDL_Event event;
        while (SDL_PollEvent(&event)) {
            if (event.type == SDL_EVENT_QUIT ||
                event.type == SDL_EVENT_WINDOW_CLOSE_REQUESTED) {
                quit_requested = true;
            }
        }
        SDL_Delay(16);
    }

    const auto vk_destroy_surface = reinterpret_cast<PFN_vkDestroySurfaceKHR>(
        vk_get_proc(instance, "vkDestroySurfaceKHR"));
    if (vk_destroy_surface) {
        vk_destroy_surface(instance, surface, nullptr);
    }
    const auto vk_destroy_instance = reinterpret_cast<PFN_vkDestroyInstance>(
        vk_get_proc(instance, "vkDestroyInstance"));
    if (vk_destroy_instance) {
        vk_destroy_instance(instance, nullptr);
    }
    dlclose(loader);
    SDL_DestroyWindow(window);
    SDL_Quit();

    if (g_providers_listed && g_surface_created) {
        Verdict("SR3SMOKE: PASS clean shutdown after Vulkan surface test");
        return 0;
    }
    Verdict("SR3SMOKE: FAIL incomplete smoke run");
    return 1;
}
