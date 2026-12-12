import json
from pathlib import Path
from unittest.mock import AsyncMock

import pytest
from tests.support.ai import ENV, render_task
from tests.support.ai import PERSONA_PROFILES
from tests.support.ai import build_intelligence
from tests.support.ai import personas

from vibedebate.ai.config import AISettings
from vibedebate.ai.debates.dto import (
    ChatSeed,
    ChatSuggestion,
    ChatSuggestionResult,
    SubtopicReview,
)
from vibedebate.ai.providers.dto import AIUsage


@pytest.mark.parametrize("key", PERSONA_PROFILES)
def test_profiles_render_only_selected_identity_and_level_with_small_budget(key):
    profile = PERSONA_PROFILES[key]
    for level in profile.levels:
        context = {"side": "defense", "persona": {"style": key}, "difficulty": level}
        rendered = render_task("opponent", context=context)
        assert f"Сложность {level}:" in rendered
        for other in profile.levels:
            assert (f"Сложность {other}:" in rendered) == (other == level)
        for other in PERSONA_PROFILES.values():
            if personas.identity_template(other):
                identity = (
                    ENV.get_template(personas.identity_template(other)).render().strip()
                )
                assert (identity in rendered) == (other.key == key)
        config = ENV.get_template("components/opponent_config.jinja").render(
            persona_template=personas.identity_template(profile),
            difficulty_template=personas.difficulty_template(profile, level),
            experimental_persona=profile.experimental,
            historical_persona=profile.historical,
        )
        assert len(config) < 2300


def test_basic_has_no_identity_and_simpleton_rejects_third_level():
    assert personas.identity_template(PERSONA_PROFILES["basic"]) is None
    assert PERSONA_PROFILES["simpleton"].levels == (1, 2)
    with pytest.raises(ValueError):
        render_task(
            "opponent",
            context={
                "side": "attack",
                "persona": {"style": "simpleton"},
                "difficulty": 3,
            },
        )


def test_defense_generators_use_personality_and_attack_and_analysis_do_not():
    context = {"side": "defense", "persona": {"style": "heidegger"}, "difficulty": 3}
    marker = (
        ENV.get_template(personas.identity_template(PERSONA_PROFILES["heidegger"]))
        .render()
        .strip()
    )
    for task in ("defense", "suggest", "plan"):
        assert marker in render_task(task, context=context, count=3)
    assert marker not in render_task("suggest", context=context | {"side": "attack"})
    assert marker not in render_task("attack", context=context)
    assert marker not in render_task("analysis", context=context)


def test_catalog_and_prompt_registry_match():
    catalog = json.loads(
        (Path(__file__).parents[2] / "vibedebate/seed/catalog.json").read_text(
            encoding="utf-8"
        )
    )
    personas = [
        row["fields"] for row in catalog if row["model"].endswith("OpponentPersona")
    ]
    assert {p["key"] for p in personas} == set(PERSONA_PROFILES)
    for p in personas:
        assert tuple(p["available_difficulties"]) == PERSONA_PROFILES[p["key"]].levels
        assert set(p["base_prompt_config"]["difficulty_labels"]) == {
            str(n) for n in p["available_difficulties"]
        }


@pytest.mark.asyncio
async def test_attack_payload_cannot_leak_opponent_personality():
    intelligence = build_intelligence(
        object(),
        AISettings(
            deepseek_base_url="https://ai.test", deepseek_model="fake", _env_file=None
        ),
    )
    data = dict(title="Title", description="Description", seed_claim="Claim")
    context = dict(
        side="attack",
        persona={"style": "kant"},
        difficulty=3,
        opponent_position="Opposite",
        user_position="Position",
    )
    intelligence.generation.generate = AsyncMock(
        side_effect=[
            (ChatSuggestionResult(ChatSuggestion(**data, hint="Hint")), AIUsage()),
            (
                SubtopicReview(
                    candidate_conclusion="Claim", input_refusal=None, candidate_refusal=None
                ),
                AIUsage(),
            ),
        ]
    )
    await intelligence.generate_chat_subtopic(context)
    payload = intelligence.generation.generate.call_args_list[0].args[2]
    assert not {"persona", "difficulty"} & payload.keys()
    assert payload["assigned_position"] == "Position"
    assert payload["other_position"] == "Opposite"
    intelligence.generation.generate = AsyncMock(
        return_value=(ChatSeed(**data), AIUsage())
    )
    await intelligence.generate_chat_seed(context)
    assert (
        not {"persona", "difficulty"}
        & intelligence.generation.generate.call_args.args[2].keys()
    )
