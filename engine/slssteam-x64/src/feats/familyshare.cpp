#include "familyshare.hpp"

#include "../config.hpp"
#include "../globals.hpp"
#include "../log.hpp"

#include <mutex>
#include <unordered_set>

namespace
{
std::mutex g_mutex;
std::uint32_t g_accountId = 0;
std::unordered_set<std::uint32_t> g_borrowedApps;
}

void FamilyShare::observeOwnership(std::uint32_t appId, bool success, const CAppOwnershipInfo* info)
{
	const std::uint32_t self = g_currentSteamId.accountId();
	if (self != 0)
	{
		std::lock_guard lock(g_mutex);
		if (g_accountId != self)
		{
			g_accountId = self;
			g_borrowedApps.clear();
		}
	}

	if (!appId || !success || !info || self == 0)
	{
		return;
	}

	const bool ownerIsOther = info->owner != 0 && info->owner != self;
	const bool realOwnerIsOther = info->realOwner != 0 && info->realOwner != self;
	const std::uint32_t lender = ownerIsOther ? info->owner : info->realOwner;
	if ((!info->familyShared && !ownerIsOther && !realOwnerIsOther) || !lender)
	{
		return;
	}

	std::lock_guard lock(g_mutex);
	if (g_borrowedApps.insert(appId).second)
	{
		g_pLog->info(
			"FamilySharing: recorded lender %u for AppId=%u (familyShared=%i)\n",
			lender, appId, static_cast<int>(info->familyShared));
	}
}

bool FamilyShare::isHiddenFromServer(std::uint32_t appId)
{
	if (!appId || !g_config.disableFamilyLock.get())
	{
		return false;
	}

	// Every launched game is hidden from the server (GamesPlayed and
	// SharedLibraryStopPlaying), whether it comes from a game profile or from
	// the account's own library. The client still reports it locally.
	return true;
}
