"""The programs that can work as the app's AI."""
from backend.ai_providers.antigravity import Antigravity
from backend.ai_providers.base import Provider
from backend.ai_providers.claude import ClaudeCode
from backend.ai_providers.codex import Codex
from backend.ai_providers.custom import CustomCommand
from backend.ai_providers.gemini import Gemini

PROVIDERS: dict[str, Provider] = {
    provider.id: provider for provider in (Codex(), ClaudeCode(), Gemini(), Antigravity(), CustomCommand())
}
