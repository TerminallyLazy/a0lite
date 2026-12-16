"""One optional, editable follow-up after a successful interactive turn."""

import asyncio
import json
import re
from dataclasses import replace

from core import config, kernel
from core.extensions import Call, after, before, extensible, wrap
from extensions import agent, chat, llm, paste, steer, wait
from extensions import input as box

GHOST = "prompt_suggestion.text"
TIMEOUT = 12
AUTOMATED = re.compile(r"(?:ultrathink: *)?(?:delegated task|\[system\]|\[user attached|\[sent to this session)", re.I)
running: asyncio.Task | None = None  # A0 Lite owns one chat per process
previous_usage: dict = {}


@extensible
def offerable(text: str, request: str) -> str:
    """Keep a single short user message, never a command, control sequence or attachment echo."""
    text = text.strip()
    if not text.isprintable() or not any(char.isalnum() for char in text):
        return ""
    text = " ".join(text.split())
    if len(text) > 180 or len(text.split()) >= 20 or text.casefold() == " ".join(request.split()).casefold():
        return ""
    if text.startswith(("/", "```")) or AUTOMATED.match(text) or text.casefold() in {"none", "nothing", "n/a", "no suggestion"}:
        return ""
    if paste.MARK.search(text) or re.search(r"\[image\b", text, re.I):
        return ""
    return text


@extensible
async def predict(request: str, answer: str) -> str:
    """Sample the active provider once, bypassing turn retries, empty-reply healing and cache accounting."""
    provider, model = llm.current()
    if provider.body.get("reasoning", {}).get("experimental", {}).get("persistent"):
        return ""  # a preview must not start another day-long run with a hosted clock
    # Request body overrides must not replace our prompt or enable provider-side tools.
    omit = {"tools", "tool_choice", "parallel_tool_calls", "instructions", "system", "messages", "input", "contents", "systemInstruction"}
    provider = replace(provider, body={key: value for key, value in provider.body.items() if key not in omit})
    exchange = {"user": request[:2000], "assistant": answer[-4000:]}
    messages = [
        {"role": "system", "content": config.prompt("prompt-suggestion")},
        {"role": "user", "content": json.dumps(exchange, ensure_ascii=False)},
    ]
    reply = await llm.APIS[provider.api](provider, model, messages, lambda _: None, None)
    return "" if reply.get("tool_calls") else offerable(reply.get("content") or "", request)


def finish() -> None:
    """Restore the foreground reply's counts before another request can start."""
    global running
    running = None
    llm.usage.clear()
    llm.usage.update(previous_usage)


@before("extensions.agent.turn", order=-1)
@before("extensions.llm.complete")  # also covers standalone compaction
@before("extensions.chat.end")
def discard(call: Call | None = None) -> None:
    """Invalidate the task immediately, even if the provider is slow to cancel."""
    if running:
        running.cancel()
        finish()
    if box.boxes:
        box.boxes[0]._extras.pop(GHOST, None)


def idle(target: box.Box) -> bool:
    """Only the active, empty session composer, never a dialog, busy turn or recalled draft."""
    return (
        len(box.boxes) == 1 and box.boxes[0] is target and target.history is box.history
        and target.past is None and not (target.done or target.label or target.secret or target.text)
        and not (kernel.busy() or agent.working or steer.queued or steer.waiting or wait.timer)
    )


async def sample(target: box.Box, request: str, answer: str) -> None:
    """A failed or superseded prediction should be indistinguishable from no suggestion."""
    try:
        if not idle(target):
            return
        async with asyncio.timeout(TIMEOUT):
            text = await predict(request, answer)
    except Exception:
        return  # Provider errors can contain private response text.
    finally:
        current = running is asyncio.current_task()
        if current:
            finish()
    if current and text and idle(target):
        target._extras[GHOST] = text
        box.refresh()


@after("extensions.agent.turn")  # before steer.follow takes the next queued message
def suggest(call: Call) -> None:
    """Only a message from the composer can start a sample, not a background wake or external thread."""
    global running, previous_usage
    if call.exception or not box.boxes or not box.history or not agent.messages or steer.waiting or steer.queued:
        return
    request, reply = call.args[0], agent.messages[-1]
    if request != box.history[-1] or not (request := paste.MARK.sub(" ", request).strip()):
        return
    if reply.get("role") != "assistant" or reply.get("tool_calls") or not reply.get("content"):
        return
    previous_usage = llm.usage.copy()
    running = chat.start(sample(box.boxes[0], request, reply["content"]))


@after("extensions.input.insert")
@after("extensions.input.press")
def edited(call: Call) -> None:
    """Typing, pasting and recalling history dismiss the suggestion even if the edit is undone."""
    target = call.args[0]
    if target.text and target.history is box.history:
        discard()


@box.on("tab")
@box.on("escape")
def choose(target: box.Box, key: str) -> bool:
    """Tab makes the preview one undoable edit. Only the normal Enter handler sends it."""
    if not (text := target._extras.get(GHOST)) or not idle(target):
        return False
    discard()
    if key == "tab":
        target.edit(0, 0, text)
    return True


@wrap("extensions.input.draw")
def preview(call: Call, proceed):
    """Render a copy so even during a redraw the suggestion is never part of the draft or history."""
    target, *args = call.args
    final = args[0] if args else call.kwargs.get("final", False)
    if final or not (text := target._extras.get(GHOST)) or not idle(target):
        return proceed()
    # Keep the cursor cell empty and renew the dim style at each possible line break.
    view = replace(target, text=" " + " ".join(box.paint("hint", word) for word in text.split()))
    call.args = (view, *args)
    result = proceed()
    target.drawn, target.width = view.drawn, view.width
    return result


@after("extensions.input.hints")
def hints(call: Call) -> None:
    if GHOST in call.args[0]._extras:
        call.result = ["Tab Accept", "Esc Dismiss"]
