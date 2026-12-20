#pragma once

#include <cstdint>

#include "../sdk/CAppOwnershipInfo.hpp"

namespace FamilyShare
{
// Records Steam's original (pre-override) ownership result so natively
// family-shared apps can be hidden from outbound reports without disturbing
// games the account actually owns.
void observeOwnership(std::uint32_t appId, bool success, const CAppOwnershipInfo* info);

// True for every app while family lock disablement is on. Such apps are removed
// from CMsgClientGamesPlayed and from incoming SharedLibraryStopPlaying entries,
// so the server never creates a sharing lease and the profile shows nothing.
bool isHiddenFromServer(std::uint32_t appId);
} // namespace FamilyShare
