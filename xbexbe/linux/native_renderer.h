#pragma once
#include "gpu/vulkan.h"
namespace app {
bool InitVulkanUi(const gpu::VulkanHandles& handles);
void BeginRendererUiFrame();
}
