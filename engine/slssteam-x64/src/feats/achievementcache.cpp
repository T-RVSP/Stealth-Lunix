#include "achievementcache.hpp"

#include "manifestcode.hpp"
#include "stats_policy.hpp"

#include "../config.hpp"
#include "../log.hpp"

#include "../sdk/CProtoBufMsgBase.hpp"
#include "../sdk/protobufs/steammessages_clientserver_userstats.pb.h"

#include <map>
#include <mutex>
#include <unordered_map>
#include <unordered_set>

namespace
{
constexpr std::size_t kMaxPendingApps = 64;
constexpr std::size_t kMaxStatsPerApp = 4096;
constexpr uint32_t kMaxHeaderBytes = 1024;

struct PendingStats
{
	CMsgClientStoreUserStats2 base; // latest non-stats fields (settor/settee/crc)
	std::vector<uint8_t> header;    // latest CMsgProtoBufHeader bytes
	std::map<uint32_t, uint32_t> stats;
	uint32_t messages = 0;
};

std::mutex g_mutex;
std::unordered_set<uint32_t> g_running;
std::unordered_map<uint32_t, PendingStats> g_pending;

// Maps a game_id from an outgoing stats message to the real AppId of a
// currently running game. Returns 0 when it cannot be attributed (the message
// then passes through untouched).
uint32_t resolveRunningAppId(uint64_t gameId)
{
	if (!gameId || (gameId >> 24) != 0)
		return 0;
	const uint32_t candidate = static_cast<uint32_t>(gameId);

	{
		std::lock_guard lock(g_mutex);
		if (g_running.contains(candidate))
			return candidate;
	}

	// FakeAppIds mapping (used only when family lock is off, kept as a
	// defensive reverse lookup in case a message carries the fake id).
	const auto fakeAppIds = g_config.fakeAppIds.get();
	for (const auto& [realAppId, fakeAppId] : fakeAppIds)
	{
		if (!realAppId || fakeAppId != candidate)
			continue;
		std::lock_guard lock(g_mutex);
		if (g_running.contains(realAppId))
			return realAppId;
	}
	if (fakeAppIds.contains(0) && fakeAppIds.at(0) == candidate)
	{
		std::lock_guard lock(g_mutex);
		if (g_running.size() == 1)
			return *g_running.begin();
	}
	return 0;
}

bool bufferMessage(const CMsgClientStoreUserStats2& msg,
                   const uint8_t* pHdr, uint32_t cbHdr)
{
	if (!g_config.disableFamilyLock.get() || !msg.has_game_id())
		return false;
	if (!pHdr || !cbHdr || cbHdr > kMaxHeaderBytes)
		return false;

	const uint32_t realAppId = resolveRunningAppId(msg.game_id());
	if (!realAppId)
		return false;

	std::lock_guard lock(g_mutex);
	auto it = g_pending.find(realAppId);
	if (it == g_pending.end())
	{
		if (g_pending.size() >= kMaxPendingApps)
		{
			g_pLog->warn("AchievementCache: pending table full, passing appid %u through\n",
			             realAppId);
			return false;
		}
		it = g_pending.emplace(realAppId, PendingStats{}).first;
	}
	PendingStats& pending = it->second;
	pending.base = msg;
	pending.base.clear_stats();
	pending.header.assign(pHdr, pHdr + cbHdr);
	if (msg.explicit_reset())
		pending.stats.clear();
	for (int i = 0; i < msg.stats_size(); ++i)
	{
		const auto& stat = msg.stats(i);
		if (!stat.has_stat_id())
			continue;
		if (pending.stats.size() >= kMaxStatsPerApp &&
		    !pending.stats.contains(stat.stat_id()))
		{
			g_pLog->warn("AchievementCache: stat table full for appid %u, dropping stat %u\n",
			             realAppId, stat.stat_id());
			continue;
		}
		pending.stats[stat.stat_id()] = stat.has_stat_value() ? stat.stat_value() : 0;
	}
	++pending.messages;
	g_pLog->info("AchievementCache: buffered %d stat(s) for appid %u (msg %llu), total=%zu\n",
	             msg.stats_size(), realAppId,
	             static_cast<unsigned long long>(msg.game_id()),
	             pending.stats.size());
	return true;
}

bool buildFlushBody(const PendingStats& pending, uint32_t realAppId,
                    std::vector<uint8_t>& out)
{
	CMsgClientStoreUserStats2 msg = pending.base;
	msg.clear_stats();
	msg.set_game_id(realAppId);
	for (const auto& [statId, statValue] : pending.stats)
	{
		auto* stat = msg.add_stats();
		stat->set_stat_id(statId);
		stat->set_stat_value(statValue);
	}
	const std::size_t size = msg.ByteSizeLong();
	if (!size)
		return false;
	out.resize(size);
	return msg.SerializeToArray(out.data(), static_cast<int>(size));
}
} // namespace

bool AchievementCache::consumeFrame(const uint8_t* pHdr, uint32_t cbHdr,
                                    const uint8_t* pBody, uint32_t cbBody)
{
	if (!g_config.disableFamilyLock.get())
		return false;
	if (!pHdr || !pBody)
		return false;

	CMsgClientStoreUserStats2 msg;
	if (!msg.ParseFromArray(pBody, cbBody))
	{
		g_pLog->warn("AchievementCache: StoreUserStats2 parse failed (cbBody=%u)\n", cbBody);
		return false;
	}
	return bufferMessage(msg, pHdr, cbHdr);
}

bool AchievementCache::consumeClassic(CProtoBufMsgBase* pMsg)
{
	if (!pMsg || pMsg->type != EMSG_STORE_USER_STATS2)
		return false;
	if (!g_config.disableFamilyLock.get())
		return false;
	const auto* body = pMsg->getBody<CMsgClientStoreUserStats2>();
	if (!body || !pMsg->header)
		return false;
	const std::size_t headerSize = pMsg->header->ByteSizeLong();
	if (!headerSize || headerSize > kMaxHeaderBytes)
		return false;
	std::vector<uint8_t> header(headerSize);
	if (!pMsg->header->SerializeToArray(header.data(), static_cast<int>(headerSize)))
		return false;
	return bufferMessage(*body, header.data(), static_cast<uint32_t>(header.size()));
}

void AchievementCache::observeRunningApps(const std::vector<uint32_t>& runningAppIds)
{
	std::vector<uint32_t> closed;
	{
		std::lock_guard lock(g_mutex);
		std::unordered_set<uint32_t> next(runningAppIds.begin(), runningAppIds.end());
		for (const auto& [appId, pending] : g_pending)
		{
			if (!next.contains(appId))
				closed.push_back(appId);
		}
		g_running = std::move(next);
	}
	if (closed.empty())
		return;

	for (const uint32_t appId : closed)
	{
		PendingStats pending;
		{
			std::lock_guard lock(g_mutex);
			const auto it = g_pending.find(appId);
			if (it == g_pending.end())
				continue;
			pending = it->second;
		}
		std::vector<uint8_t> body;
		if (!buildFlushBody(pending, appId, body))
		{
			g_pLog->warn("AchievementCache: failed to serialize pending stats for appid %u\n", appId);
			std::lock_guard lock(g_mutex);
			g_pending.erase(appId);
			continue;
		}
		const bool sent = ManifestCode::sendClientFrame(
			EMSG_STORE_USER_STATS2, pending.header, body);
		if (!sent)
		{
			g_pLog->warn("AchievementCache: send failed for appid %u, stats kept for retry\n", appId);
			continue;
		}
		g_pLog->info("AchievementCache: sent %zu stat(s) for real appid %u with real game_id to server\n",
		             pending.stats.size(), appId);
		std::lock_guard lock(g_mutex);
		g_pending.erase(appId);
	}
}
