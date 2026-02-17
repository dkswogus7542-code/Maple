# MapleStory DPM Calculator (Prototype)

온라인 게임 메이플스토리의 직업 스킬 구조(수동/버프/자동/설치기)를 반영해, 입력한 스펙 공격력 기준으로 DPM을 계산하는 시뮬레이터입니다.

## 지원 모델

- **수동 시전형**: 딜레이(delay) 동안 다른 수동 스킬 시전 불가, 쿨타임 관리
- **버프형**: 시전 후 일정 시간 동안 공격력 배율/최종 데미지 배율 적용
- **자동 시전형**: 주기적으로 독립 타격
- **설치기**: 수동 1회 설치 후 지속 시간 동안 독립 타격

데미지 기본식:

```text
Damage = (스펙공격력) × (데미지퍼센트 / 100) × (타격횟수) × (버프 공격력배율) × (버프 데미지배율)
```

## 사용 방법

```bash
python dpm_calculator.py profiles/hero_sample.json 35000 --duration 180
```

출력:

- 총 누적 데미지
- DPM
- 스킬별 누적 데미지

## 직업 프로필(JSON) 스키마 요약

```json
{
  "name": "ClassName",
  "manual_priority": ["BuffA", "SummonA", "MainAttack"],
  "manual_skills": [
    {"name": "MainAttack", "delay": 0.72, "cooldown": 0, "damage_percent": 300, "hit_count": 6}
  ],
  "buff_skills": [
    {
      "name": "BuffA",
      "delay": 0.6,
      "cooldown": 120,
      "duration": 60,
      "attack_multiplier": 1.2,
      "damage_multiplier": 1.1,
      "target_skills": ["MainAttack"]
    }
  ],
  "auto_skills": [
    {
      "name": "AutoA",
      "cooldown": 0,
      "damage_percent": 200,
      "hit_count": 2,
      "interval": 1.5,
      "starts_active": true
    }
  ],
  "summon_skills": [
    {
      "name": "SummonA",
      "delay": 0.75,
      "cooldown": 45,
      "duration": 30,
      "interval": 1.5,
      "damage_percent": 220,
      "hit_count": 4
    }
  ]
}
```

## 테스트

```bash
python -m unittest discover -s tests
```
