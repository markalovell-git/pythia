from PyQt6.QtCore import QThread, pyqtSignal

from app.common.constants import (
    DEFAULT_AI_PROVIDER,
    DEFAULT_ANTHROPIC_MODEL,
    DEFAULT_OLLAMA_MODEL,
    DEFAULT_OLLAMA_URL,
    DEFAULT_OPENAI_MODEL,
)
from app.frontend.services import llm_client

# Keeps references alive so Python's GC doesn't destroy a thread while it runs.
_active: set = set()


class StreamWorker(QThread):
    """Streams an LLM response, emitting one chunk signal per piece of text."""

    chunk = pyqtSignal(str)
    error = pyqtSignal(str)

    def __init__(self, ai_settings: dict, system: str, messages: list[dict], think: bool = True):
        super().__init__()
        self._ai_settings = ai_settings
        self._system = system
        self._messages = messages
        self._think = think
        self._cancelled = False
        _active.add(self)
        self.finished.connect(lambda: _active.discard(self))

    def cancel(self, *slots) -> None:
        """Stop streaming and emit nothing more.

        The model call can't be interrupted mid-chunk, so the thread runs to
        the next chunk and stops. Pass the caller's ``finished`` slots to
        disconnect them too; ``finished`` itself still fires for cleanup.
        """
        self._cancelled = True
        for sig in (self.chunk, self.error):
            try:
                sig.disconnect()
            except TypeError:
                pass
        for slot in slots:
            try:
                self.finished.disconnect(slot)
            except TypeError:
                pass

    def run(self):
        provider = self._ai_settings.get("ai_provider", DEFAULT_AI_PROVIDER)
        key = (
            self._ai_settings.get("anthropic_key")
            if provider == "anthropic"
            else self._ai_settings.get("openai_key")
            if provider == "openai"
            else ""
        )
        if provider == "anthropic":
            model = self._ai_settings.get("anthropic_model") or DEFAULT_ANTHROPIC_MODEL
        elif provider == "openai":
            model = self._ai_settings.get("openai_model") or DEFAULT_OPENAI_MODEL
        else:
            model = self._ai_settings.get("ollama_model") or DEFAULT_OLLAMA_MODEL
        try:
            for text in llm_client.stream_chat(
                provider=provider,
                api_key=key or "",
                model=model,
                base_url=self._ai_settings.get("ollama_url") or DEFAULT_OLLAMA_URL,
                system=self._system,
                messages=self._messages,
                think=self._think,
            ):
                if self._cancelled:
                    return
                self.chunk.emit(text)
        except Exception as e:
            if not self._cancelled:
                self.error.emit(str(e))
