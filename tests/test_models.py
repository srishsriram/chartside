"""The model page: cards match the serve profiles, and the running model comes from the server."""

import asyncio
import re
from pathlib import Path

import httpx

from agent.models import ModelCatalog, file_name, load_cards

PROFILES = Path(__file__).parents[1] / "models" / "profiles.ps1"


def catalog_for(handler: httpx.MockTransport) -> ModelCatalog:
    return ModelCatalog("http://model.test/v1", handler)


def serving(model_id: str) -> httpx.MockTransport:
    data = [{"id": model_id, "object": "model", "created": 0, "owned_by": "llamacpp"}]
    return httpx.MockTransport(lambda _: httpx.Response(200, json={"object": "list", "data": data}))


def refuse(_: httpx.Request) -> httpx.Response:
    raise httpx.ConnectError("refused")


def test_every_card_is_a_serve_profile_with_the_same_file() -> None:
    text = PROFILES.read_text(encoding="utf-8")
    profiles = dict(re.findall(r"'([\w-]+)'\s*= @\{.*?File = '([^']+)'", text))
    assert {card["id"]: card["file"] for card in load_cards()} == profiles


def test_file_name_drops_windows_and_unix_folders() -> None:
    assert file_name("D:\\models\\a\\b.gguf") == file_name("/models/b.gguf") == "b.gguf"


def test_running_model_is_the_one_the_server_reports() -> None:
    card = next(c for c in load_cards() if c["id"] == "e4b-q4")
    found = asyncio.run(catalog_for(serving("D:\\models\\" + card["file"])).overview())
    assert (found["running"], found["running_name"]) == ("e4b-q4", card["name"])


def test_an_unknown_model_is_named_but_matches_no_card() -> None:
    found = asyncio.run(catalog_for(serving("/models/other.gguf")).overview())
    assert (found["running"], found["running_name"]) == (None, "other.gguf")


def test_no_model_is_running_when_the_server_is_down_or_loading() -> None:
    loading = httpx.MockTransport(lambda _: httpx.Response(503, json={"error": "loading"}))
    for transport in (httpx.MockTransport(refuse), loading):
        found = asyncio.run(catalog_for(transport).overview())
        assert (found["running"], found["running_name"]) == (None, None)
