#pragma once

#include <cstdint>
#include <vector>

class CProtoBufMsgBase;

// Achievements/stats write-back for hidden launches.
//
// While DisableFamilyShareLock is on, every launched game is hidden from the
// Steam server's GamesPlayed view. StoreUserStats2 messages (eMsg 5466) the
// client sends while the game runs are held in memory (merged per stat id,
// keyed by the real AppId) and sent to the server with the real AppId when the
// game closes, so achievements really unlock server-side without the game
// ever appearing as running on the profile.
namespace AchievementCache
{
	// WebSocket outgoing path. Returns true when the frame was consumed and
	// must not be forwarded now (buffered until game close).
	bool consumeFrame(const uint8_t* pHdr, uint32_t cbHdr,
	                  const uint8_t* pBody, uint32_t cbBody);

	// Classic CProtoBufMsgBase::Send path. Returns true when consumed.
	bool consumeClassic(CProtoBufMsgBase* pMsg);

	// Tracks the real AppIds present in the outgoing CMsgClientGamesPlayed.
	// Pending stats for apps that are no longer running are flushed with their
	// real AppId; a failed send stays buffered for the next update.
	void observeRunningApps(const std::vector<uint32_t>& runningAppIds);
}
