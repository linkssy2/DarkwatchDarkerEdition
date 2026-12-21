cmake_minimum_required(VERSION 3.25)
project(darkwatch_xbe LANGUAGES C CXX)
option(DARKWATCH_RELEASE "Build a quiet runtime for the own-ISO launcher" OFF)
option(DARKWATCH_PRIVATE_ONLINE "Build private native online integration" OFF)
option(DARKWATCH_ONLINE "Include early online play without diagnostic test controls" OFF)
if(DARKWATCH_RELEASE AND DARKWATCH_PRIVATE_ONLINE)
    message(FATAL_ERROR "Private online integration cannot be packaged as a release")
endif()
# The accepted secondary-motion solver is part of every build. Clear the retired
# comparison option when reusing an older build directory.
unset(DARKWATCH_KAWAII_PROTOTYPE CACHE)
option(DARKWATCH_GRENADE_PAIR_FIXTURE "Build the private 2026-10-29 grenade pickup test" OFF)
if(DARKWATCH_RELEASE AND DARKWATCH_GRENADE_PAIR_FIXTURE)
    message(FATAL_ERROR "Private test fixtures cannot be enabled in a release build")
endif()
if(DARKWATCH_GRENADE_PAIR_FIXTURE)
    set_property(SOURCE src/common/character_content.cpp APPEND PROPERTY
        COMPILE_DEFINITIONS DARKWATCH_GRENADE_PAIR_FIXTURE=20261029)
    message(STATUS "Private grenade fixture admission enabled; this executable is not a release payload")
endif()
set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
include("${CMAKE_CURRENT_SOURCE_DIR}/../third_party/XboxXBERecomp/cmake/XbeRecomp.cmake")
set(XBE_HOST_SOURCES "${CMAKE_CURRENT_SOURCE_DIR}/src/common/game_info.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/common/campaign_diagnostic.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/common/pause_presentation.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/common/language.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/common/script_timing.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/common/boss_intro.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/common/script_resume.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/common/fatal_assert.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/common/shader_preparation.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/common/render_shaders.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/common/skin_palette_diagnostic.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/common/skin_palette.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/common/third_person_weapon.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/common/first_person_body_geometry.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/common/controls.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/common/ground_pound.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/common/cheats.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/common/revolver_ammo.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/common/carry_all_weapons.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/common/coop_respawn_weapons.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/common/grenade_switch.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/common/weapon_input.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/common/weapon_wheel.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/common/honest_crosshair.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/common/versus_menu.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/common/camera_input.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/common/corpse_grab.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/common/audio_settings.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/common/monster_audio.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/common/menu_cursor.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/common/native_menu.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/common/desktop_quit.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/common/coop.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/common/online_menu.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/common/online_native_setup.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/common/online_session_probe.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/common/online_named_events.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/common/online_campaign_barrier.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/common/online_story_events.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/common/online_encounter_authority.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/common/online_npc_ragdolls.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/common/online_cinematics.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/common/online_area_travel.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/common/online_characters.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/common/coop_characters.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/common/campaign_replay.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/common/coop_saves.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/common/save_storage.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/common/save_profile_io.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/common/character_selection.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/common/character_preview.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/common/character_content.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/common/character_runtime.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/common/character_secondary.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/common/character_melee.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/common/character_throw.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/common/character_audio.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/common/character_voice_diagnostic.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/common/prompts.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/common/graphics.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/common/online_notifications.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/common/graphics_route.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/common/graphics_camera.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/common/ambient_occlusion.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/common/third_person_visibility.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/common/third_person_death.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/common/third_person_aim.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/common/hit_marker.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/common/third_person_body.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/common/third_person_locomotion.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/common/third_person_reload.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/common/starter_grip.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/common/graphics_cinematic.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/common/graphics_presentation.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/common/motion_blur.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/common/graphics_view.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/common/ragdolls.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/common/gib_melee.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/common/blood_impacts.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/common/player_corpses.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/common/graphics_reticle.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/common/graphics_hud.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/common/publisher_card.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/common/hd_ui.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/common/skip_intro.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/common/cri_diagnostic.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/common/cri_lifetime.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/common/sound_pool.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/common/horse_diagnostic.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/common/horse_voice_diagnostic.cpp")
set_source_files_properties("${CMAKE_CURRENT_SOURCE_DIR}/src/common/ragdolls.cpp"
        "${CMAKE_CURRENT_SOURCE_DIR}/src/common/third_person_locomotion.cpp"
        PROPERTIES COMPILE_DEFINITIONS DARKWATCH_PRIVATE_CLIPS)
list(APPEND XBE_HOST_SOURCES
        "${CMAKE_CURRENT_SOURCE_DIR}/src/common/ejected_clips.cpp"
        "${CMAKE_CURRENT_SOURCE_DIR}/src/common/ejected_clips_contacts.cpp"
        "${CMAKE_CURRENT_SOURCE_DIR}/src/common/ejected_clips_runtime.cpp")
set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS config/game.toml)
file(STRINGS config/game.toml GAME_PARTITIONS REGEX "^partitions *=")
string(REGEX MATCH "[0-9]+" GAME_PARTITIONS "${GAME_PARTITIONS}")
if(NOT GAME_PARTITIONS)
    message(FATAL_ERROR "game.toml must declare the generated partition count")
endif()
add_xbe_image(darkwatch_xbe default.xbe game.toml ${GAME_PARTITIONS} game)
if(DARKWATCH_PRIVATE_ONLINE OR DARKWATCH_ONLINE)
    target_sources(darkwatch_xbe PRIVATE src/common/online_guide/xbe_online_guest_net.cpp)
endif()
if(DARKWATCH_PRIVATE_ONLINE)
    target_compile_definitions(darkwatch_xbe PRIVATE DARKWATCH_PRIVATE_ONLINE)
endif()
if(DARKWATCH_ONLINE)
    target_compile_definitions(darkwatch_xbe PRIVATE DARKWATCH_ONLINE)
endif()
if(WIN32)
    enable_language(RC)
    set(DARKWATCH_ICON "${CMAKE_CURRENT_SOURCE_DIR}/../launcher/assets/insignia.ico")
    configure_file(src/common/game.rc.in "${CMAKE_CURRENT_BINARY_DIR}/game.rc" @ONLY)
    target_sources(darkwatch_xbe PRIVATE "${CMAKE_CURRENT_BINARY_DIR}/game.rc")
    set_property(SOURCE "${CMAKE_CURRENT_BINARY_DIR}/game.rc" APPEND PROPERTY OBJECT_DEPENDS "${DARKWATCH_ICON}")
endif()
# Any shader-generation/cache change invalidates the portable preparation stamp.
set(SHADER_PREPARATION_INPUTS
    "${CMAKE_CURRENT_SOURCE_DIR}/src/common/render_shaders.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/common/render_shaders.h"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/common/shader_preparation.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/common/shader_preparation.h"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/common/shader_preparation_catalogue.h"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/common/shader_preparation_observed.h"
    "${CMAKE_CURRENT_SOURCE_DIR}/config/game.toml"
    "${CMAKE_CURRENT_SOURCE_DIR}/../third_party/XboxXBERecomp/runtime/gpu/shaders.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/../third_party/XboxXBERecomp/runtime/gpu/shaders.h"
    "${CMAKE_CURRENT_SOURCE_DIR}/../third_party/XboxXBERecomp/runtime/gpu/vertex.h"
    "${CMAKE_CURRENT_SOURCE_DIR}/../third_party/XboxXBERecomp/runtime/gpu/state.h"
    "${CMAKE_CURRENT_SOURCE_DIR}/../third_party/XboxXBERecomp/runtime/gpu/d3d12.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/../third_party/XboxXBERecomp/runtime/gpu/gtao.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/../third_party/XboxXBERecomp/runtime/gpu/gtao.h"
    "${CMAKE_CURRENT_SOURCE_DIR}/../third_party/XboxXBERecomp/runtime/gpu/xegtao/XeGTAO.h"
    "${CMAKE_CURRENT_SOURCE_DIR}/../third_party/XboxXBERecomp/runtime/gpu/xegtao/types.inl"
    "${CMAKE_CURRENT_SOURCE_DIR}/../third_party/XboxXBERecomp/runtime/gpu/xegtao/core.inl"
    "${CMAKE_CURRENT_SOURCE_DIR}/../third_party/XboxXBERecomp/runtime/gpu/backend.h")
set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS ${SHADER_PREPARATION_INPUTS})
set(SHADER_PREPARATION_FINGERPRINT "")
foreach(shader_input IN LISTS SHADER_PREPARATION_INPUTS)
    file(SHA256 "${shader_input}" shader_digest)
    string(APPEND SHADER_PREPARATION_FINGERPRINT "${shader_digest}\n")
endforeach()
string(SHA256 SHADER_PREPARATION_DIGEST "${SHADER_PREPARATION_FINGERPRINT}")
file(GENERATE OUTPUT "${CMAKE_CURRENT_BINARY_DIR}/shader_preparation_build.h"
    CONTENT "#pragma once\ninline constexpr char kShaderPreparationBuild[] = \"${SHADER_PREPARATION_DIGEST}\";\n")
target_include_directories(darkwatch_xbe PRIVATE "${CMAKE_CURRENT_BINARY_DIR}")
add_executable(darkwatch_hd_ui_builder src/tools/prepare_hd_ui.cpp)
# Native narrow-path APIs must accept Unicode Windows profile names (Windows 10 1903+).
foreach(native_target darkwatch_xbe darkwatch_hd_ui_builder)
    target_link_options(${native_target} PRIVATE "LINKER:/manifest:embed"
        "LINKER:/manifestinput:${CMAKE_CURRENT_SOURCE_DIR}/src/common/windows.manifest")
    set_property(TARGET ${native_target} APPEND PROPERTY LINK_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/src/common/windows.manifest")
endforeach()
target_include_directories(darkwatch_hd_ui_builder PRIVATE src)
target_link_libraries(darkwatch_hd_ui_builder PRIVATE tomlplusplus::tomlplusplus windowscodecs ole32)
file(GLOB_RECURSE HD_UI_RESTORED_SOURCES CONFIGURE_DEPENDS
    "${CMAKE_CURRENT_SOURCE_DIR}/hd_ui/*.png" "${CMAKE_CURRENT_SOURCE_DIR}/hd_ui/*.toml")
file(GENERATE OUTPUT "${CMAKE_CURRENT_BINARY_DIR}/hd-ui-inputs.txt" CONTENT "${HD_UI_RESTORED_SOURCES}\n")
add_custom_command(OUTPUT "${CMAKE_CURRENT_BINARY_DIR}/hd-ui.pack"
    COMMAND darkwatch_hd_ui_builder "${CMAKE_CURRENT_SOURCE_DIR}/../game_files/packfile.pck" "${CMAKE_CURRENT_BINARY_DIR}/hd-ui.pack" "${CMAKE_CURRENT_SOURCE_DIR}/hd_ui"
    DEPENDS darkwatch_hd_ui_builder "${CMAKE_CURRENT_SOURCE_DIR}/../game_files/packfile.pck"
        "${CMAKE_CURRENT_BINARY_DIR}/hd-ui-inputs.txt" ${HD_UI_RESTORED_SOURCES}
    VERBATIM)
add_custom_target(darkwatch_hd_ui_assets DEPENDS "${CMAKE_CURRENT_BINARY_DIR}/hd-ui.pack")
add_dependencies(darkwatch_xbe darkwatch_hd_ui_assets)
# Keep diagnostic and release binaries separate; symbols stay local for crash triage.
if(DARKWATCH_RELEASE)
    target_compile_definitions(darkwatch_xbe PRIVATE XBE_RELEASE)
    # Generated hook declarations must see the inline, inert release observers.
    target_compile_options(darkwatch_xbe PRIVATE "SHELL:-include common/release_diagnostics.h")
    # Keep private symbols useful without embedding a developer's workspace path.
    target_link_options(darkwatch_xbe PRIVATE -Wl,/pdbaltpath:darkwatch_xbe.pdb)
    target_link_options(darkwatch_hd_ui_builder PRIVATE -Wl,/pdbaltpath:darkwatch_hd_ui_builder.pdb)
else()
    target_compile_options(darkwatch_xbe PRIVATE -UNDEBUG)
endif()
# The original pad callback supplies gated UI navigation through SDL.
target_compile_definitions(darkwatch_xbe PRIVATE IMGUI_IMPL_WIN32_DISABLE_GAMEPAD)

target_link_libraries(darkwatch_xbe PRIVATE winhttp shell32 comdlg32 windowscodecs ole32)
