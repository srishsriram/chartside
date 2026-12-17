"""What the model page shows: the tested models, and which one is loaded right now.

agent/models.json holds the cards. Its "measured" blocks are written from evals/results/
by `python -m evals.report --write`. The running model is read from the model server on
every request, never from .env, so the page can't name a model that isn't loaded.
"""

import json
import re
from pathlib import Path
from typing import Any, cast

import httpx

CARDS_PATH = Path(__file__).with_name("models.json")
TIMEOUT_SECONDS = 3.0


def load_cards() -> list[dict[str, Any]]:
    return cast(list[dict[str, Any]], json.loads(CARDS_PATH.read_text(encoding="utf-8")))


def file_name(model_id: str) -> str:
    """llama-server reports the model's full path; only the file name leaves the API."""
    return re.split(r"[\\/]", model_id)[-1]


class ModelCatalog:
    def __init__(self, base_url: str, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self.url = f"{base_url.rstrip('/')}/models"
        self.transport = transport  # tests pass a mock
        self.cards = load_cards()

    async def loaded_file(self) -> str | None:
        """The loaded model's file name, or None if the server is down or still loading."""
        try:
            async with httpx.AsyncClient(
                timeout=TIMEOUT_SECONDS, transport=self.transport
            ) as client:
                response = (await client.get(self.url)).raise_for_status()
        except httpx.HTTPError:
            return None
        served = cast(list[dict[str, Any]], response.json().get("data") or [])
        return file_name(str(served[0]["id"])) if served else None

    async def overview(self) -> dict[str, Any]:
        loaded = await self.loaded_file()
        card = next((c for c in self.cards if c["file"] == loaded), None)
        return {
            "models": self.cards,
            "running": card["id"] if card else None,
            "running_name": card["name"] if card else loaded,
        }
