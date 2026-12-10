#pragma once
#include <cstdint>
namespace trial_guest_net {
bool Enabled();
void BindCurrentThread();
uint32_t LinkState();
}
