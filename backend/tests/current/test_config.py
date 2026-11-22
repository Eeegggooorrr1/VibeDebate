from pydantic import ValidationError
import pytest

from vibedebate.ai.config import AISettings
from vibedebate.core.config import CacheSettings


@pytest.mark.parametrize(
    "settings_type, required",
    [
        (AISettings, {"deepseek_base_url", "deepseek_model"}),
        (CacheSettings, {"redis_url", "cache_namespace"}),
    ],
)
def test_environment_specific_settings_have_no_fallbacks(
    monkeypatch, settings_type, required
):
    for field in required:
        monkeypatch.delenv(field.upper(), raising=False)

    with pytest.raises(ValidationError) as error:
        settings_type(_env_file=None)

    missing = {
        entry["loc"][0] for entry in error.value.errors() if entry["type"] == "missing"
    }
    assert missing == required
