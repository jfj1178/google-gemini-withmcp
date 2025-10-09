from __future__ import annotations

import asyncio
from typing import Any, Dict, List

import google.generativeai as genai


class GeminiClient:
    """Wrapper around the Google Generative AI client for chat interactions."""

    def __init__(self, api_key: str, model: str) -> None:
        if not api_key:
            raise ValueError("A valid Gemini API key is required to initialise the client.")

        self.api_key = api_key
        self.model_name = model
        genai.configure(api_key=api_key)

    @staticmethod
    def _convert_history(history: List[Dict[str, str]]) -> List[dict[str, Any]]:
        converted: List[dict[str, Any]] = []
        for item in history:
            role = item.get("role")
            content = item.get("content", "")
            if role not in {"user", "model"}:
                continue
            converted.append({"role": role, "parts": [content]})
        return converted

    async def send_message(
        self,
        message: str,
        history: List[Dict[str, str]] | None = None,
        generation_config: Dict[str, Any] | None = None,
        model: str | None = None,
    ) -> Dict[str, Any]:
        """Send a chat message to Gemini asynchronously."""

        history = history or []
        generation_config = generation_config or {}

        def _run() -> Dict[str, Any]:
            chosen_model = model or self.model_name
            chat_model = genai.GenerativeModel(
                chosen_model,
                generation_config=generation_config or None,
            )
            chat_session = chat_model.start_chat(history=self._convert_history(history))
            response = chat_session.send_message(message)
            text = getattr(response, "text", None)
            candidates = []
            if hasattr(response, "candidates"):
                for candidate in response.candidates or []:
                    candidates.append(
                        {
                            "finish_reason": getattr(candidate, "finish_reason", None),
                            "safety_ratings": [
                                rating.to_dict() if hasattr(rating, "to_dict") else rating
                                for rating in getattr(candidate, "safety_ratings", [])
                            ],
                        }
                    )
            return {
                "text": text,
                "raw": response.to_dict() if hasattr(response, "to_dict") else None,
                "candidates": candidates,
            }

        return await asyncio.to_thread(_run)
