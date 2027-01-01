// Standalone Linux desktop entry. RecompLauncher and CLI use the same setup worker directly.
#include <SDL3/SDL.h>
#include <imgui.h>
#include <backends/imgui_impl_sdl3.h>
#include <backends/imgui_impl_sdlrenderer3.h>
#include <misc/cpp/imgui_stdlib.h>
#include <png.h>
#include <algorithm>
#include <cstdio>
#include <filesystem>
#include <string>
#include <string_view>
#include <vector>
#include "common/online_guide/rexliveless/fonts.inc"

namespace {
SDL_Texture* Cover(SDL_Renderer* renderer, const std::string& base) {
    png_image img{};
    img.version = PNG_IMAGE_VERSION;
    if (!png_image_begin_read_from_file(&img, (base + "/support/cover.png").c_str())) return nullptr;
    img.format = PNG_FORMAT_RGBA;
    if (img.width > 4096 || img.height > 4096) { png_image_free(&img); return nullptr; }
    std::vector<unsigned char> bytes(PNG_IMAGE_SIZE(img));
    if (!png_image_finish_read(&img, nullptr, bytes.data(), 0, nullptr)) return nullptr;
    auto* texture = SDL_CreateTexture(renderer, SDL_PIXELFORMAT_RGBA32, SDL_TEXTUREACCESS_STATIC, img.width, img.height);
    if (texture) SDL_UpdateTexture(texture, nullptr, bytes.data(), int(img.width) * 4);
    return texture;
}

// SDL's file dialog may complete off the main thread.
void SDLCALL Selected(void*, const char* const* paths, int) {
    SDL_Event e{};
    e.type = SDL_EVENT_USER;
    e.user.code = paths ? 0 : 1;
    e.user.data1 = SDL_strdup(paths ? (paths[0] ? paths[0] : "") : SDL_GetError());
    if (!SDL_PushEvent(&e)) SDL_free(e.user.data1);
}

struct Job {
    SDL_Process* process{};
    std::string pending, status, releaseUrl;
    float progress{};
    bool error{}, playing{}, preparing{}, checking{};

    void Start(const std::string& script, std::vector<std::string> options) {
        std::vector<const char*> args{script.c_str()};
        for (auto& s : options) args.push_back(s.c_str());
        args.push_back(nullptr);
        auto props = SDL_CreateProperties();
        SDL_SetPointerProperty(props, SDL_PROP_PROCESS_CREATE_ARGS_POINTER, args.data());
        SDL_SetNumberProperty(props, SDL_PROP_PROCESS_CREATE_STDOUT_NUMBER, SDL_PROCESS_STDIO_APP);
        SDL_SetBooleanProperty(props, SDL_PROP_PROCESS_CREATE_STDERR_TO_STDOUT_BOOLEAN, true);
        process = SDL_CreateProcessWithProperties(props);
        SDL_DestroyProperties(props);
        playing = options.front() == "--play";
        checking = options.front() == "--check-updates";
        releaseUrl.clear();
        preparing = options.front() == "--prepare" || options.front() == "--verify" ||
                    options.front() == "--use-install" || options.front() == "--copy-install";
        progress = 0;
        pending.clear();
        error = !process;
        status = error ? SDL_GetError() : checking ? "Checking GitLab and GitHub..." : "Starting...";
    }
    void Read() {
        auto* pipe = SDL_GetProcessOutput(process);
        if (!pipe) return;
        char chunk[2048];
        while (size_t n = SDL_ReadIO(pipe, chunk, sizeof chunk)) {
            pending.append(chunk, n);
            size_t end;
            while ((end = pending.find('\n')) != std::string::npos) {
                auto line = pending.substr(0, end);
                pending.erase(0, end + 1);
                int start = 0;
                constexpr std::string_view lab = "https://gitlab.com/linkssy4/darkwatch-darker-edition/-/releases/v";
                constexpr std::string_view hub = "https://github.com/linkssy2/DarkwatchDarkerEdition/releases/tag/v";
                const auto page = line.starts_with(hub) ? hub : lab;
                if (checking && line.starts_with(page) && line.size() > page.size() && line.size() <= page.size() + 14 &&
                    line.find_first_not_of("0123456789.", page.size()) == std::string::npos)
                    releaseUrl = line;
                else if (std::sscanf(line.c_str(), "progress %f %n", &progress, &start) == 1 && start > 0)
                    status = line.substr(start);
                else if (!line.empty()) status = line.substr(0, 350);
            }
        }
    }
    bool Finished() {
        Read();
        int code = -1;
        if (!SDL_WaitProcess(process, false, &code)) return false;
        Read();
        SDL_DestroyProcess(process);
        process = nullptr;
        error = code != 0;
        if (checking) {
            if (error) {
                releaseUrl.clear();
                status = "Could not check for updates. Try again later.";
            }
        } else if (!error) status = preparing ? "Ready to play." : "Language selected.";
        else if (status.empty() || status == "Starting...") status = "Could not finish. Check the game files and try again.";
        return true;
    }
};
}

int main(int argc, char** argv) {
    if (argc != 6) return 2;
    const std::string base = argv[1], script = base + "/Darkwatch.sh";
    const std::string defaultDir = argv[3], state = argv[4];
    std::string installDir = argv[2], destination = installDir;
    bool ready = state == "ready", fresh = state == "new";
    bool expanded = std::string(argv[5]) == "enhanced", configure = !ready, skip = false;
    bool storage = state == "storage-error", unavailable = storage, newLocation = false;
    enum class Picker { None, Game, Previous, Russian, Storage };
    Picker picker = Picker::None;
    bool running = true, migrating = false;
    Job job, updates;
    auto installRussian = [&](const char* file) { job.Start(script, {std::string("--install-russian=") + file}); };
    std::string path, previous;
    if (state == "repair") job.status = "Choose the original game files to repair this installation.";
    auto chooseStorage = [&] {
        storage = true;
        destination = installDir;
        job.status.clear();
    };
    auto selectFolder = [&](const char* folder) {
        std::filesystem::path dir(folder);
        dir = dir.lexically_normal();
        if (!dir.has_filename()) dir = dir.parent_path();
        std::error_code ec;
        if (dir.filename() != "darkwatch-darker-edition" &&
            !std::filesystem::exists(dir / "native-linux-ready.json", ec))
            dir /= "darkwatch-darker-edition";
        destination = dir.string();
        job.status.clear();
    };
    SDL_Window* window{};
    SDL_Renderer* renderer{};
    if (!SDL_Init(SDL_INIT_VIDEO | SDL_INIT_GAMEPAD) ||
        !SDL_CreateWindowAndRenderer("Darkwatch: Darker Edition", 940, 520, 0, &window, &renderer)) {
        std::fprintf(stderr, "Darkwatch setup: %s\n", SDL_GetError());
        return 1;
    }
    auto* cover = Cover(renderer, base);
    ImGui::CreateContext();
    auto& io = ImGui::GetIO();
    io.IniFilename = nullptr;
    io.ConfigFlags |= ImGuiConfigFlags_NavEnableKeyboard | ImGuiConfigFlags_NavEnableGamepad;
    ImFontConfig cfg;
    cfg.FontDataOwnedByAtlas = false;
    io.Fonts->AddFontFromMemoryTTF(const_cast<unsigned char*>(font_regular), sizeof font_regular, 21, &cfg);
    auto* title = io.Fonts->AddFontFromMemoryTTF(const_cast<unsigned char*>(font_semibold), sizeof font_semibold, 30, &cfg);
    if (!ImGui_ImplSDL3_InitForSDLRenderer(window, renderer) || !ImGui_ImplSDLRenderer3_Init(renderer)) return 1;
    auto& style = ImGui::GetStyle();
    style.WindowPadding = {0, 0};
    style.FramePadding = {10, 7};
    style.ItemSpacing = {10, 10};
    style.FrameBorderSize = 1;
    style.Colors[ImGuiCol_WindowBg] = ImColor(14, 16, 19);
    style.Colors[ImGuiCol_Text] = ImColor(237, 232, 216);
    style.Colors[ImGuiCol_Border] = ImColor(80, 85, 92);
    style.Colors[ImGuiCol_Button] = ImColor(30, 34, 40);
    style.Colors[ImGuiCol_ButtonHovered] = ImColor(137, 36, 44);
    style.Colors[ImGuiCol_ButtonActive] = ImColor(102, 20, 27);
    style.Colors[ImGuiCol_FrameBg] = ImColor(24, 27, 32);
    style.Colors[ImGuiCol_FrameBgHovered] = ImColor(58, 35, 41);
    style.Colors[ImGuiCol_PlotHistogram] = ImColor(154, 42, 50);
    if (state == "verify") job.Start(script, {"--verify"});
    while (running) {
        SDL_Event event;
        while (SDL_PollEvent(&event)) {
            ImGui_ImplSDL3_ProcessEvent(&event);
            if (event.type == SDL_EVENT_QUIT && !job.process && picker == Picker::None) running = false;
            if (event.type == SDL_EVENT_DROP_FILE && !job.process && picker == Picker::None && event.drop.data) {
                if (storage) { selectFolder(event.drop.data); continue; }
                const char* ext = SDL_strrchr(event.drop.data, '.');
                if (!configure && ext && (!SDL_strcasecmp(ext, ".zip") || !SDL_strcasecmp(ext, ".bin"))) {
                    installRussian(event.drop.data);
                    continue;
                }
                if (migrating && previous.empty()) previous = event.drop.data;
                else path = event.drop.data;
                configure = true;
            }
            if (event.type == SDL_EVENT_USER) {
                const auto* file = static_cast<const char*>(event.user.data1);
                if (event.user.code) {
                    job.error = true;
                    job.status = picker == Picker::Russian
                        ? "File picker unavailable. Drop the Russian ZIP or language_text.bin here."
                        : "Enter a path or drag the file here.";
                } else if (file && *file) {
                    if (picker == Picker::Storage) selectFolder(file);
                    else if (picker == Picker::Russian) installRussian(file);
                    else (picker == Picker::Previous ? previous : path) = file;
                }
                picker = Picker::None;
                SDL_free(event.user.data1);
            }
        }
        if (updates.process) updates.Finished();
        if (job.process && job.Finished()) {
            if (job.playing) {
                if (!job.error) break;
                SDL_ShowWindow(window);
            }
            if (job.preparing && !job.error) {
                if (storage) installDir = destination;
                ready = true;
                fresh = configure = migrating = storage = unavailable = newLocation = false;
            }
        }
        if (job.process && job.playing) { SDL_Delay(150); continue; }
        ImGui_ImplSDLRenderer3_NewFrame();
        ImGui_ImplSDL3_NewFrame();
        ImGui::NewFrame();
        ImGui::SetNextWindowPos({0, 0});
        ImGui::SetNextWindowSize(io.DisplaySize);
        ImGui::Begin("Darkwatch", nullptr, ImGuiWindowFlags_NoDecoration | ImGuiWindowFlags_NoMove);
        float left = 26, width = io.DisplaySize.x - 52;
        if (cover && width > 745) {
            float w, h;
            SDL_GetTextureSize(cover, &w, &h);
            float art = std::min(width * .4f, (io.DisplaySize.y - 36) * w / h);
            ImGui::SetCursorPos({18, (io.DisplaySize.y - art * h / w) * .5f});
            ImGui::Image(ImTextureID(cover), {art, art * h / w});
            left += art + 20;
            width -= art + 20;
        }
        ImGui::SetCursorPos({left, 25});
        ImGui::BeginChild("Content", {width, io.DisplaySize.y - 36});
        ImGui::PushFont(title);
        ImGui::TextUnformatted("DARKWATCH");
        ImGui::PopFont();
        ImGui::SameLine(width - 185);
        ImGui::BeginDisabled(updates.process || job.process || picker != Picker::None);
        if (updates.releaseUrl.empty()) {
            if (ImGui::Button("Check for updates", {185, 34})) updates.Start(script, {"--check-updates"});
        } else if (ImGui::Button("Open release page", {185, 34}) && !SDL_OpenURL(updates.releaseUrl.c_str())) {
            updates.status = "Open this link in your browser: " + updates.releaseUrl;
        }
        ImGui::EndDisabled();
        ImGui::TextColored(ImColor(211, 87, 81), "D A R K E R   E D I T I O N");
        if (!updates.status.empty()) ImGui::TextWrapped("%s", updates.status.c_str());
        ImGui::Separator();
        ImGui::Spacing();
        ImGui::BeginDisabled(picker != Picker::None || job.process);
        float half = (width - 10) / 2;
        if (job.process && job.preparing) {
            ImGui::TextUnformatted("Game and save location");
            ImGui::TextWrapped("%s", (storage ? destination : installDir).c_str());
            ImGui::Spacing();
            ImGui::TextWrapped("Keep the drive connected until setup finishes.");
        } else if (storage) {
            ImGui::TextUnformatted("Install location");
            if (unavailable)
                ImGui::TextWrapped("Storage unavailable. Reconnect the drive and use the existing game, or choose another folder.");
            else
                ImGui::TextWrapped("Browse or drop a folder to set the game and save location. You can also edit the full path below.");
            ImGui::SetNextItemWidth(-1);
            ImGui::InputTextWithHint("##destination", "Full path to the game data folder", &destination,
                                     ImGuiInputTextFlags_ElideLeft);
            if (ImGui::IsItemHovered()) ImGui::SetTooltip("%s", destination.c_str());
            if (ImGui::Button("Browse", {half, 35})) {
                picker = Picker::Storage;
                SDL_ShowOpenFolderDialog(Selected, nullptr, window, nullptr, false);
            }
            ImGui::SameLine();
            if (ImGui::Button("Default", {half, 35})) destination = defaultDir;
            ImGui::TextWrapped(ready ? "Copy to an empty folder and keep the original, or select a game you already moved."
                                     : "Choose an empty folder for a new install or select a prepared game to use it in place.");
            ImGui::BeginDisabled(destination.empty());
            ImGui::PushStyleColor(ImGuiCol_Button, ImU32(ImColor(106, 29, 37)));
            if (ready) {
                if (ImGui::Button("Copy game and saves", {width, 38}))
                    job.Start(script, {"--copy-install", destination, "--copy-source=" + installDir});
            } else if (ImGui::Button("Use for new install", {width, 38})) {
                installDir = destination;
                storage = unavailable = false;
                fresh = newLocation = true;
                job.status.clear();
            }
            ImGui::PopStyleColor();
            if (ImGui::Button("Use existing game", {half, 35}))
                job.Start(script, {"--use-install", destination});
            ImGui::EndDisabled();
            ImGui::SameLine();
            if (ImGui::Button(unavailable ? "Close" : "Back", {half, 35})) {
                if (unavailable) running = false;
                storage = false;
                job.status.clear();
            }
        } else if (configure) {
            if (migrating) {
                if (ImGui::Button("Previous install", {176, 35})) {
                    picker = Picker::Previous;
                    SDL_ShowOpenFolderDialog(Selected, nullptr, window, nullptr, false);
                }
                ImGui::SameLine();
                ImGui::SetNextItemWidth(-1);
                ImGui::InputTextWithHint("##old", "Darkwatch or GameData folder", &previous, ImGuiInputTextFlags_ElideLeft);
                ImGui::TextWrapped("Close the old game first. Add a disc or extracted files below only if you played directly from the ISO.");
            } else ImGui::TextUnformatted("Select your original Xbox game");
            if (ImGui::Button("Disc image", {half, 40})) {
                static const SDL_DialogFileFilter filters[] = {{"Xbox disc", "iso;xiso"}};
                picker = Picker::Game;
                SDL_ShowOpenFileDialog(Selected, nullptr, window, filters, 1, nullptr, false);
            }
            ImGui::SameLine();
            if (ImGui::Button("Extracted folder", {half, 40})) {
                picker = Picker::Game;
                SDL_ShowOpenFolderDialog(Selected, nullptr, window, nullptr, false);
            }
            ImGui::SetNextItemWidth(-1);
            ImGui::InputTextWithHint("##source", "Drop a disc or folder here, or enter its path", &path);
            if (!migrating && fresh) {
                ImGui::Checkbox("Expanded characters, models and animations", &expanded);
                ImGui::TextDisabled("Fresh installs only. Adds approximately 2.8 GiB.");
            } else if (!migrating) ImGui::TextDisabled("Using your existing character selection.");
            if (!ready) {
                if (ImGui::Button("Install location", {176, 35})) chooseStorage();
                ImGui::SameLine();
                ImGui::SetNextItemWidth(-1);
                ImGui::InputText("##install", &installDir, ImGuiInputTextFlags_ReadOnly | ImGuiInputTextFlags_ElideLeft);
                if (ImGui::IsItemHovered() || ImGui::IsItemFocused()) ImGui::SetTooltip("%s", installDir.c_str());
            }
            ImGui::BeginDisabled(migrating ? previous.empty() : path.empty());
            ImGui::PushStyleColor(ImGuiCol_Button, ImU32(ImColor(106, 29, 37)));
            if (ImGui::Button(migrating ? "COPY GAME AND SAVES" : "PREPARE GAME", {width, 43})) {
                std::vector<std::string> args{"--prepare"};
                if (newLocation) args.push_back("--install-dir=" + installDir);
                if (!path.empty()) args.push_back("--game=" + path);
                if (migrating) args.push_back("--migrate-from=" + previous);
                else if (expanded) args.push_back("--enhanced");
                job.Start(script, args);
            }
            ImGui::PopStyleColor();
            ImGui::EndDisabled();
            if (fresh && ImGui::Button(migrating ? "Back" : "Import previous install", {width, 34})) {
                migrating = !migrating;
                job.status.clear();
                path.clear();
            }
            if (ready && ImGui::Button("Back", {width, 34})) configure = false;
        } else {
            ImGui::PushStyleColor(ImGuiCol_Button, ImU32(ImColor(106, 29, 37)));
            if (ImGui::Button("PLAY", {width, 49})) {
                std::vector<std::string> args{"--play"};
                if (skip) args.push_back("--skip-intro");
                job.Start(script, args);
                if (job.process) SDL_HideWindow(window);
            }
            ImGui::PopStyleColor();
            ImGui::Checkbox("Skip intro", &skip);
            ImGui::Spacing();
            ImGui::TextUnformatted("Text language");
            if (ImGui::Button("English", {half, 35})) job.Start(script, {"--set-language", "en"});
            ImGui::SameLine();
            if (ImGui::Button("Brazilian Portuguese", {half, 35})) job.Start(script, {"--install-portuguese"});
            ImGui::TextUnformatted("Russian text");
            if (ImGui::Button("Download and install", {half, 35})) job.Start(script, {"--install-russian"});
            ImGui::SameLine();
            if (ImGui::Button("Install from file", {half, 35})) {
                static const SDL_DialogFileFilter filters[] = {{"Russian translation", "zip;bin"}};
                picker = Picker::Russian;
                SDL_ShowOpenFileDialog(Selected, nullptr, window, filters, 1, nullptr, false);
            }
            if (ImGui::Button("Install location", {half, 35})) chooseStorage();
            ImGui::SameLine();
            if (ImGui::Button("Verify or repair", {half, 35})) configure = true;
        }
        ImGui::EndDisabled();
        if (job.process) ImGui::ProgressBar(job.progress, {width, 12}, "");
        if (!job.status.empty()) {
            ImGui::PushStyleColor(ImGuiCol_Text, job.error ? ImU32(ImColor(252, 139, 115)) : ImU32(ImColor(206, 196, 173)));
            ImGui::TextWrapped("%s", job.status.c_str());
            ImGui::PopStyleColor();
        }
        ImGui::EndChild();
        ImGui::End();
        ImGui::Render();
        SDL_RenderClear(renderer);
        ImGui_ImplSDLRenderer3_RenderDrawData(ImGui::GetDrawData(), renderer);
        SDL_RenderPresent(renderer);
        SDL_Delay(24);
    }
    if (updates.process) SDL_DestroyProcess(updates.process);
    ImGui_ImplSDLRenderer3_Shutdown();
    ImGui_ImplSDL3_Shutdown();
    ImGui::DestroyContext();
    SDL_DestroyTexture(cover);
    SDL_DestroyRenderer(renderer);
    SDL_DestroyWindow(window);
    SDL_Quit();
    return 0;
}
