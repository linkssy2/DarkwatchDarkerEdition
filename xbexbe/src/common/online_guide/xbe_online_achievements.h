#pragma once
#include "xbe_online_account.h"
#include <algorithm>
#include <stdexcept>
#include <string>
#include <set>
#include <vector>

namespace trial_online {
struct Achievement {
    uint64_t id=0;std::string group,name,description;unsigned points=0;bool earned=false;
};
inline std::vector<Achievement> ParseAchievements(const nlohmann::json& response){
    const auto& groups=response.at("groups");
    if(!groups.is_array()||groups.size()>64)throw std::invalid_argument("Invalid achievement groups");
    std::vector<Achievement> result;std::set<uint64_t> ids;
    for(const auto& group:groups){
        const auto title=AccountText(group,"displayName",128);
        const auto& rows=group.at("achievements");
        if(!rows.is_array()||rows.size()>512||result.size()+rows.size()>2048)throw std::invalid_argument("Invalid achievement list");
        for(const auto& row:rows){
            if(!row.at("id").is_number_integer()||row.at("id").get<int64_t>()<=0||
               !row.at("points").is_number_integer()||row.at("points").get<int64_t>()<0||row.at("points").get<int64_t>()>100000||
               !row.at("earned").is_boolean())throw std::invalid_argument("Invalid achievement");
            Achievement a;a.id=row.at("id").get<uint64_t>();a.group=title;
            a.name=AccountText(row,"name",256);a.description=AccountText(row,"description",2048);
            a.points=row.at("points").get<unsigned>();a.earned=row.at("earned").get<bool>();
            if(a.name.empty()||!ids.insert(a.id).second)throw std::invalid_argument("Duplicate achievement");
            result.push_back(std::move(a));
        }
    }return result;
}
struct AchievementTracker {
    bool initialized=false;std::set<uint64_t> earned;
    std::vector<Achievement> Observe(const std::vector<Achievement>& rows){
        std::vector<Achievement> unlocked;
        for(const auto& row:rows)if(row.earned&&earned.insert(row.id).second&&initialized)unlocked.push_back(row);
        initialized=true;return unlocked;
    }
};
}
