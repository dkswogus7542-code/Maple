import unittest

from dpm_calculator import JobProfile, DpmSimulator


class SimulatorTests(unittest.TestCase):
    def test_manual_damage_formula(self):
        profile = JobProfile.from_dict(
            {
                "name": "t",
                "manual_priority": ["a"],
                "manual_skills": [
                    {
                        "name": "a",
                        "delay": 1.0,
                        "cooldown": 0,
                        "damage_percent": 200,
                        "hit_count": 3,
                    }
                ],
            }
        )
        result = DpmSimulator(profile, base_attack=1000).simulate(duration=1.0)
        self.assertAlmostEqual(result["total_damage"], 6000.0, places=5)

    def test_buff_applied(self):
        profile = JobProfile.from_dict(
            {
                "name": "t",
                "manual_priority": ["buff", "strike"],
                "manual_skills": [
                    {
                        "name": "strike",
                        "delay": 1,
                        "cooldown": 0,
                        "damage_percent": 100,
                        "hit_count": 1,
                    }
                ],
                "buff_skills": [
                    {
                        "name": "buff",
                        "delay": 0,
                        "cooldown": 999,
                        "duration": 5,
                        "attack_multiplier": 2.0,
                        "damage_multiplier": 1.0,
                    }
                ],
            }
        )
        result = DpmSimulator(profile, base_attack=1000).simulate(duration=2.0)
        # 2 casts of strike with 2x attack
        self.assertAlmostEqual(result["total_damage"], 4000.0, places=5)


if __name__ == "__main__":
    unittest.main()
