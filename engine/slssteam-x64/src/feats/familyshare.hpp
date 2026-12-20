#pragma once

#include <cstdint>

#include "../sdk/CAppOwnershipInfo.hpp"

namespace FamilyShare
{
// Records Steam's original (pre-override) ownership result so natively
// family-shared apps can be hidden from outbound reports without disturbing
// games the account actually owns.
void observeOwnership(std::uint32_t appId, bool success, const CAppOwnershipInfo* info);

// True when the app is an added app without a native license, or a natively
// borrowed family-shared app. Such apps are removed from CMsgClientGamesPlayed
// and from incoming SharedLibraryStopPlaying entries while family lock
// disablement is on, so the server never creates a sharing lease for them.
bool isHiddenFromServer(std::uint32_t appId);
} // namespace FamilyShare
