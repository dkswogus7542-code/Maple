from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple
import json
import argparse


@dataclass
class BuffState:
    name: str
    attack_multiplier: float = 1.0
    damage_multiplier: float = 1.0
    target_skills: Optional[List[str]] = None
    expires_at: float = 0.0

    def applies_to(self, skill_name: str) -> bool:
        if self.target_skills is None:
            return True
        return skill_name in self.target_skills


@dataclass
class SkillBase:
    name: str
    cooldown: float
    damage_percent: float
    hit_count: int


@dataclass
class ManualSkill(SkillBase):
    delay: float


@dataclass
class BuffSkill:
    name: str
    delay: float
    cooldown: float
    duration: float
    attack_multiplier: float = 1.0
    damage_multiplier: float = 1.0
    target_skills: Optional[List[str]] = None


@dataclass
class AutoSkill(SkillBase):
    interval: float
    starts_active: bool = True


@dataclass
class SummonSkill(SkillBase):
    delay: float
    duration: float
    interval: float


@dataclass
class JobProfile:
    name: str
    manual_priority: List[str]
    manual_skills: Dict[str, ManualSkill] = field(default_factory=dict)
    buff_skills: Dict[str, BuffSkill] = field(default_factory=dict)
    auto_skills: Dict[str, AutoSkill] = field(default_factory=dict)
    summon_skills: Dict[str, SummonSkill] = field(default_factory=dict)

    @staticmethod
    def from_dict(data: dict) -> "JobProfile":
        manual_skills = {
            s["name"]: ManualSkill(**s) for s in data.get("manual_skills", [])
        }
        buff_skills = {s["name"]: BuffSkill(**s) for s in data.get("buff_skills", [])}
        auto_skills = {s["name"]: AutoSkill(**s) for s in data.get("auto_skills", [])}
        summon_skills = {
            s["name"]: SummonSkill(**s) for s in data.get("summon_skills", [])
        }
        return JobProfile(
            name=data["name"],
            manual_priority=data.get("manual_priority", []),
            manual_skills=manual_skills,
            buff_skills=buff_skills,
            auto_skills=auto_skills,
            summon_skills=summon_skills,
        )


class DpmSimulator:
    def __init__(self, profile: JobProfile, base_attack: float):
        self.profile = profile
        self.base_attack = base_attack

        self.cooldowns: Dict[str, float] = {}
        self.active_buffs: Dict[str, BuffState] = {}
        self.active_summons: Dict[str, Tuple[SummonSkill, float, float]] = {}
        self.auto_next_tick: Dict[str, float] = {}

        self.damage_by_skill: Dict[str, float] = {}

    def _set_cd(self, skill_name: str, cd: float, now: float) -> None:
        if cd <= 0:
            self.cooldowns[skill_name] = now
            return
        self.cooldowns[skill_name] = now + cd

    def _off_cooldown(self, skill_name: str, now: float) -> bool:
        return self.cooldowns.get(skill_name, 0.0) <= now + 1e-9

    def _purge_expired(self, now: float) -> None:
        expired_buffs = [k for k, v in self.active_buffs.items() if v.expires_at <= now + 1e-9]
        for key in expired_buffs:
            del self.active_buffs[key]

        expired_summons = [
            k for k, (_, _, end_time) in self.active_summons.items() if end_time <= now + 1e-9
        ]
        for key in expired_summons:
            del self.active_summons[key]

    def _damage_multiplier_for(self, skill_name: str) -> Tuple[float, float]:
        atk = 1.0
        dmg = 1.0
        for buff in self.active_buffs.values():
            if buff.applies_to(skill_name):
                atk *= buff.attack_multiplier
                dmg *= buff.damage_multiplier
        return atk, dmg

    def _calc_damage(self, skill_name: str, damage_percent: float, hit_count: int) -> float:
        atk_mul, dmg_mul = self._damage_multiplier_for(skill_name)
        return self.base_attack * atk_mul * (damage_percent / 100.0) * hit_count * dmg_mul

    def _add_damage(self, skill_name: str, amount: float) -> None:
        self.damage_by_skill[skill_name] = self.damage_by_skill.get(skill_name, 0.0) + amount

    def _tick_independent_sources(self, from_time: float, to_time: float) -> None:
        if to_time <= from_time:
            return

        # Always-active auto skills
        for name, skill in self.profile.auto_skills.items():
            if not skill.starts_active:
                continue
            next_tick = self.auto_next_tick.get(name, 0.0)
            if next_tick < from_time:
                elapsed = from_time - next_tick
                missed = int(elapsed // skill.interval)
                next_tick += missed * skill.interval
                if next_tick < from_time:
                    next_tick += skill.interval
            while next_tick < to_time - 1e-9:
                dmg = self._calc_damage(name, skill.damage_percent, skill.hit_count)
                self._add_damage(name, dmg)
                next_tick += skill.interval
            self.auto_next_tick[name] = next_tick

        # Summon skills
        for name, (skill, next_tick, end_time) in list(self.active_summons.items()):
            while next_tick < to_time - 1e-9 and next_tick < end_time - 1e-9:
                dmg = self._calc_damage(name, skill.damage_percent, skill.hit_count)
                self._add_damage(name, dmg)
                next_tick += skill.interval
            self.active_summons[name] = (skill, next_tick, end_time)

    def _pick_next_action(self, now: float) -> Optional[Tuple[str, str]]:
        # Maintain buffs first
        for name in self.profile.manual_priority:
            if name in self.profile.buff_skills:
                buff = self.profile.buff_skills[name]
                active = self.active_buffs.get(name)
                should_cast = active is None or active.expires_at <= now + 1.0
                if should_cast and self._off_cooldown(name, now):
                    return ("buff", name)

        for name in self.profile.manual_priority:
            if name in self.profile.summon_skills:
                if self._off_cooldown(name, now):
                    return ("summon", name)
            elif name in self.profile.manual_skills:
                if self._off_cooldown(name, now):
                    return ("manual", name)

        return None

    def simulate(self, duration: float = 180.0) -> Dict[str, float]:
        now = 0.0
        while now < duration - 1e-9:
            self._purge_expired(now)
            action = self._pick_next_action(now)

            if action is None:
                next_ready = [t for t in self.cooldowns.values() if t > now]
                target_time = min(next_ready) if next_ready else duration
                target_time = min(target_time, duration)
                self._tick_independent_sources(now, target_time)
                now = target_time
                continue

            kind, name = action
            if kind == "buff":
                skill = self.profile.buff_skills[name]
                cast_end = min(now + skill.delay, duration)
                self._tick_independent_sources(now, cast_end)
                self.active_buffs[name] = BuffState(
                    name=name,
                    attack_multiplier=skill.attack_multiplier,
                    damage_multiplier=skill.damage_multiplier,
                    target_skills=skill.target_skills,
                    expires_at=cast_end + skill.duration,
                )
                self._set_cd(name, skill.cooldown, now)
                now = cast_end
                continue

            if kind == "summon":
                skill = self.profile.summon_skills[name]
                cast_end = min(now + skill.delay, duration)
                self._tick_independent_sources(now, cast_end)
                self.active_summons[name] = (skill, cast_end, cast_end + skill.duration)
                self._set_cd(name, skill.cooldown, now)
                now = cast_end
                continue

            skill = self.profile.manual_skills[name]
            damage = self._calc_damage(name, skill.damage_percent, skill.hit_count)
            self._add_damage(name, damage)
            self._set_cd(name, skill.cooldown, now)
            cast_end = min(now + skill.delay, duration)
            self._tick_independent_sources(now, cast_end)
            now = cast_end

        total = sum(self.damage_by_skill.values())
        return {
            "total_damage": total,
            "dpm": total * (60.0 / duration),
            "duration": duration,
            "damage_by_skill": self.damage_by_skill,
        }


def load_profile(path: str) -> JobProfile:
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    return JobProfile.from_dict(data)


def format_result(result: Dict[str, float]) -> str:
    lines = [
        f"Total Damage: {result['total_damage']:.2f}",
        f"DPM: {result['dpm']:.2f}",
        f"Duration: {result['duration']}s",
        "Damage by skill:",
    ]
    skill_map: Dict[str, float] = result["damage_by_skill"]
    for skill, dmg in sorted(skill_map.items(), key=lambda x: x[1], reverse=True):
        lines.append(f"  - {skill}: {dmg:.2f}")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="MapleStory DPM calculator")
    parser.add_argument("profile", help="Path to job profile JSON")
    parser.add_argument("attack", type=float, help="Character base attack")
    parser.add_argument("--duration", type=float, default=180.0, help="Simulation duration")
    args = parser.parse_args()

    profile = load_profile(args.profile)
    sim = DpmSimulator(profile, args.attack)
    result = sim.simulate(args.duration)
    print(f"Class: {profile.name}")
    print(format_result(result))


if __name__ == "__main__":
    main()
