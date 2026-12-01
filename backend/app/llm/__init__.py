from app.config import Settings
from app.llm.base import Extractor


def build_extractor(settings: Settings) -> Extractor:
    if settings.llm_provider == "openai":
        from app.llm.openai_provider import OpenAIExtractor

        if not settings.openai_api_key:
            raise RuntimeError("LLM_PROVIDER=openai needs OPENAI_API_KEY")
        return OpenAIExtractor(settings.openai_api_key, settings.openai_model)
    from app.llm.fake_provider import RegexExtractor

    return RegexExtractor(slash_order=settings.slash_date_order)


__all__ = ["Extractor", "build_extractor"]
