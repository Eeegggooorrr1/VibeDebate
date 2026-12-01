from pydantic import ValidationError
import pytest

from vibedebate.ai.config import AISettings
from vibedebate.core.config import CacheSettings
from vibedebate.services.guest.config import GuestProtectionSettings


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


def test_app_settings_inherit_dotenv_loading(tmp_path, monkeypatch):
    for name in (
        "DEEPSEEK_BASE_URL",
        "DEEPSEEK_MODEL",
        "DEEPSEEK_DEFAULT_MAX_OUTPUT_TOKENS",
        "GUEST_DAILY_API_BUDGET_USD",
    ):
        monkeypatch.delenv(name, raising=False)
    infrastructure = tmp_path / ".env"
    application = tmp_path / ".env.application"
    infrastructure.write_text(
        "DEEPSEEK_BASE_URL=https://deepseek.example\nDEEPSEEK_MODEL=deepseek-flash\n"
    )
    application.write_text(
        "DEEPSEEK_DEFAULT_MAX_OUTPUT_TOKENS=512\nGUEST_DAILY_API_BUDGET_USD=0.000000042\n"
    )
    files = (infrastructure, application)
    ai = AISettings(_env_file=files)
    guest = GuestProtectionSettings(_env_file=files)
    assert ai.deepseek_base_url == "https://deepseek.example"
    assert ai.ai_max_output_tokens == 512
    assert guest.daily_budget_usd_nanos == 42
