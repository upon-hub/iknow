from functools import lru_cache
from pathlib import Path
from typing import cast

import yaml

CONFIG_PATH = Path(__file__).resolve().parents[3] / "config" / "llm_routing.yaml"


class UnknownRoleError(KeyError):
    """Raised when a task role has no model mapping in llm_routing.yaml."""


@lru_cache(maxsize=1)
def _load_routing() -> dict[str, str]:
    if not CONFIG_PATH.exists():
        raise FileNotFoundError(f"LLM routing config not found at {CONFIG_PATH}")
    with CONFIG_PATH.open("r", encoding="utf-8") as f:
        data = yaml.safe_load(f)
    if not isinstance(data, dict):
        raise ValueError(f"Expected mapping in {CONFIG_PATH}, got {type(data).__name__}")
    return cast(dict[str, str], data)


def model_for_role(role: str) -> str:
    routing = _load_routing()
    if role not in routing:
        raise UnknownRoleError(
            f"Role '{role}' not configured. Known roles: {sorted(routing)}"
        )
    return routing[role]
