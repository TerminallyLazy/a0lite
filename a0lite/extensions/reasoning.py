"""`/reasoning`: how much the current model thinks, as the level its provider is sent with every request."""

from core import config, ui
from core.commands import command
from core.extensions import extensible

from . import agent, llm, params
from .input import Box, asking, run

FIELD = "reasoning_effort"  # where most providers take the level
LEVELS = ["none", "minimal", "low", "medium", "high", "xhigh", "max"]
DEFAULT = "default"  # no level is sent: the model thinks as much as it does by itself
OPTIONS = {DEFAULT: "As much as the model thinks by itself"} | dict.fromkeys(LEVELS, "")  # what is offered where the command is typed


@extensible
def known() -> tuple[str, list[str]]:
    """Where the current provider takes the level, as a path of `/params`, and the levels to offer: `reasoning` of the provider in the config."""
    provider = llm.current()[0]
    said = config.load()["providers"][provider.name].get("reasoning", {})
    default = llm.PRESETS.get(provider.api, {}).get("reasoning", {}).get("field", FIELD)
    return said.get("field", default), [*said.get("levels", LEVELS), *modes()]


@extensible
def modes() -> dict[str, tuple[str, str]]:
    """Alternatives to a fixed effort for this model: name to parameter path and value."""
    return {}


def parameter(body: dict, path: str):
    for key in path.split("/"):
        body = body.get(key) if isinstance(body, dict) else None
    return body


def level() -> str:
    """The level the current model is sent."""
    body = llm.current()[0].body
    for name, (path, value) in modes().items():
        if parameter(body, path) == value:
            return name
    return parameter(body, known()[0]) or DEFAULT


@command("reasoning", "How much the model thinks: reasoning, or reasoning <level>", "thinking", "effort", options=OPTIONS)
async def reasoning(args: str) -> None:
    field, levels = known()
    if not args and not asking():
        return ui.write(level())
    other, current = modes(), level()
    choices = [(DEFAULT, OPTIONS[DEFAULT]), *((name, other[name][1] if name in other else "") for name in levels)]
    pick = [DEFAULT, *levels].index(current) if current in levels else 0
    label = "Reasoning, and /reasoning <level> for a level that is not listed"
    if not (chosen := args.strip() or await run(Box(label=label, choices=choices, pick=pick))):
        return None
    changes = {field: None if chosen == DEFAULT or chosen in other else chosen}
    for name, (path, value) in other.items():
        changes[path] = value if chosen == name else None
    settings = {}
    for path, value in changes.items():
        for key in reversed(params.keys(path)):
            value = {key: value}
        config.merge(settings, value)
    config.save(settings)
    agent.note(f"/reasoning {chosen}", f"Reasoning changed to {chosen}")
