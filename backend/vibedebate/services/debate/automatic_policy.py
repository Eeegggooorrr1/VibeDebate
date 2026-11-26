from collections import Counter, defaultdict
from dataclasses import dataclass
from random import Random
from statistics import fmean
from uuid import UUID

from vibedebate.core.config.automatic import AutomaticDebateSettings
from vibedebate.schemas.internal.automatic import AutomaticTopic, PracticeSample
from vibedebate.schemas.internal.user import QuestionnaireSnapshot


@dataclass(frozen=True)
class PracticePolicy:
    settings: AutomaticDebateSettings

    def reliable_score(self, samples: list[PracticeSample]) -> float | None:
        debates = defaultdict(list)
        answers = 0
        for sample in samples:
            debates[sample.debate_id].append(sample.score)
            answers += sample.answers
        if (
            len(debates) < self.settings.minimum_debates
            or answers < self.settings.minimum_answers
        ):
            return None
        return fmean(fmean(scores) for scores in debates.values())


@dataclass(frozen=True)
class AutomaticDifficultyPolicy:
    settings: AutomaticDebateSettings
    practice: PracticePolicy

    def choose(
        self,
        available: list[int],
        profile: QuestionnaireSnapshot,
        samples: list[PracticeSample],
    ) -> int:
        levels = sorted(available)
        fallback = profile.preferred_difficulty or dict(
            self.settings.level_defaults
        ).get(profile.level, levels[0])
        known = {}
        for level in levels:
            score = self.practice.reliable_score(
                [sample for sample in samples if sample.difficulty == level]
            )
            if score is not None:
                known[level] = score
        if not known:
            return min(levels, key=lambda level: abs(level - fallback))

        strong = [
            level
            for level, score in known.items()
            if score >= self.settings.strong_score
        ]
        if strong:
            highest = max(strong)
            trial = next((level for level in levels if level > highest), highest)
            return (
                highest
                if known.get(trial, self.settings.challenge_floor)
                < self.settings.challenge_floor
                else trial
            )

        manageable = [
            level
            for level, score in known.items()
            if score >= self.settings.challenge_floor
        ]
        if manageable:
            return max(manageable)
        return max((level for level in levels if level < min(known)), default=levels[0])


@dataclass(frozen=True)
class AutomaticTopicPolicy:
    settings: AutomaticDebateSettings
    practice: PracticePolicy

    def eligible(
        self,
        topics: list[AutomaticTopic],
        excluded: set[UUID],
        recent: set[UUID],
        random: Random,
    ) -> list[AutomaticTopic]:
        without_previous = [topic for topic in topics if topic.id not in excluded]
        needed = min(len(topics), self.settings.offer_count) - len(without_previous)
        pool = without_previous
        if needed > 0:
            pool += random.sample(
                [topic for topic in topics if topic.id in excluded], needed
            )
        fresh = [topic for topic in pool if topic.id not in recent]
        return fresh if len(fresh) >= self.settings.offer_count else pool

    def shortlist(
        self,
        topics: list[AutomaticTopic],
        interests: set[UUID],
        samples: list[PracticeSample],
        random: Random,
    ) -> list[AutomaticTopic]:
        practiced = defaultdict(list)
        for sample in samples:
            practiced[sample.category_id].append(sample)
        scores = {
            category: self.practice.reliable_score(items)
            for category, items in practiced.items()
        }
        strong = {
            category
            for category, score in scores.items()
            if score is not None and score >= self.settings.strong_score
        }
        used_categories = Counter()
        result = []
        remaining = list(topics)
        preferred = [topic for topic in topics if topic.category_id in interests]
        if preferred:
            chosen = random.choice(preferred)
            remaining.remove(chosen)
            result.append(chosen)
            used_categories[chosen.category_id] += 1
        while remaining and len(result) < self.settings.candidate_count:
            pools = [
                (
                    self.settings.interest_weight,
                    [topic for topic in remaining if topic.category_id in interests],
                ),
                (
                    self.settings.strength_weight,
                    [topic for topic in remaining if topic.category_id in strong],
                ),
                (
                    self.settings.exploration_weight,
                    [
                        topic
                        for topic in remaining
                        if not practiced.get(topic.category_id)
                    ],
                ),
            ]
            available = [
                (weight, group) for weight, group in pools if group and weight > 0
            ]
            pool = (
                random.choices(
                    [group for _, group in available],
                    [weight for weight, _ in available],
                )[0]
                if available
                else remaining
            )
            least_used = min(used_categories[topic.category_id] for topic in pool)
            chosen = random.choice(
                [
                    topic
                    for topic in pool
                    if used_categories[topic.category_id] == least_used
                ]
            )
            result.append(chosen)
            used_categories[chosen.category_id] += 1
            remaining.remove(chosen)
        return result

    def diverse_sample(
        self, topics: list[AutomaticTopic], interests: set[UUID], random: Random
    ) -> list[AutomaticTopic]:
        remaining = list(topics)
        used = set()
        selected = []
        for _ in range(self.settings.offer_count):
            pool = [
                topic for topic in remaining if topic.category_id not in used
            ] or remaining
            if not selected:
                pool = [
                    topic for topic in pool if topic.category_id in interests
                ] or pool
            chosen = random.choice(pool)
            remaining.remove(chosen)
            used.add(chosen.category_id)
            selected.append(chosen)
        return selected
