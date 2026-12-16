"""The OpenAI Responses API, with an API key or a ChatGPT subscription through Codex."""

import asyncio
import base64
import json
import time
import urllib.error
import urllib.parse
import urllib.request

from core import config
from core.extensions import Call, after, before, extensible

from extensions import chat, llm
from extensions.input import Box, draw, run


PRESET = {
    "title": "OpenAI Codex",
    "description": "ChatGPT Plus/Pro subscription",
    "url": "https://chatgpt.com/backend-api/codex",
    "api": "codex",
    "key": "",
    "reasoning": {"field": "reasoning/effort"},
}
RESPONSES = {
    "title": "OpenAI Responses",
    "description": "OpenAI pay-as-you-go Responses API",
    "url": "https://api.openai.com/v1",
    "api": "responses",
    "key": "$OPENAI_API_KEY",
    "reasoning": {"field": "reasoning/effort"},
}
ASTRA = "gpt-6.3-astra"
AUTH = "https://auth.openai.com"
CLIENT = "app_EMoamEEZ73f0CkXaXp7hrann"  # the Codex command line's, which the subscription is open to
VERSION = "1.0.0"  # the client version the list of models is asked for
VALID = 15 * 60  # seconds a code to sign in with can be used
ACCESS, REFRESH = "CODEX_ACCESS_TOKEN", "CODEX_REFRESH_TOKEN"
SIGN_IN = "Not signed in to ChatGPT. Run /provider and choose it again."

def post(url: str, values: dict, form: bool = False) -> dict:
    """The JSON answer to values posted as JSON or as a form; blocks."""
    data = urllib.parse.urlencode(values) if form else json.dumps(values)
    kind = "application/x-www-form-urlencoded" if form else "application/json"
    request = urllib.request.Request(url, data.encode(), {"Content-Type": kind, "User-Agent": "a0lite"})
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def claims(token: str) -> dict:
    """What an access token says: when it expires, and the account it is for."""
    part = token.split(".")[1]
    return json.loads(base64.urlsafe_b64decode(part + "=" * (-len(part) % 4)))


@extensible
def grant(values: dict) -> str:
    """Trade a code or a refresh token for new tokens and keep them; the access token."""
    tokens = post(f"{AUTH}/oauth/token", {"client_id": CLIENT, **values}, form=True)
    config.set_env(REFRESH, tokens["refresh_token"])
    config.set_env(ACCESS, tokens["access_token"])
    return tokens["access_token"]


@extensible
async def login() -> bool:
    """Show the address and the code to sign in with and wait until that is done; False when the dialog is left."""
    device = await asyncio.to_thread(post, f"{AUTH}/api/accounts/deviceauth/usercode", {"client_id": CLIENT})
    asked = {"device_auth_id": device["device_auth_id"], "user_code": device["user_code"]}
    label = f"Open {AUTH}/codex/device and enter the code {device['user_code']}"
    box = Box(label=label, choices=[], note="Waiting for you to sign in...")

    async def wait() -> None:
        try:
            code, until = None, time.monotonic() + VALID
            while not code:
                if time.monotonic() > until:
                    raise TimeoutError("the code is no longer valid. Leave with Esc and choose the provider again")
                await asyncio.sleep(int(device["interval"]))
                try:
                    code = await asyncio.to_thread(post, f"{AUTH}/api/accounts/deviceauth/token", asked)
                except urllib.error.HTTPError as e:
                    if e.code not in (403, 404):  # which say: not signed in yet
                        raise
            code = {"code": code["authorization_code"], "code_verifier": code["code_verifier"]}
            direct = {"grant_type": "authorization_code", "redirect_uri": f"{AUTH}/deviceauth/callback"}
            await asyncio.to_thread(grant, {**direct, **code})
            box.finished.set_result("done")
        except Exception as e:
            box.note = f"Error: {e}"
            draw(box)

    waiting = asyncio.create_task(wait())
    try:
        return bool(await run(box))
    finally:
        waiting.cancel()


@after("extensions.model.choose_provider")
async def sign_in(call: Call) -> None:
    """Choosing the provider in the dialog signs in, unless the user keeps a sign-in that is there."""
    if call.exception or not call.result or llm.providers()[call.result].api != "codex":
        return
    answer = "again"
    if config.env().get(REFRESH):
        choices = [("keep", "Stay signed in"), ("again", "Sign in again")]
        answer = await run(Box(label="Signed in to ChatGPT", choices=choices))
    if not answer or answer == "again" and not await login():
        call.result = None


@before("extensions.llm.fetch")
def sign(call: Call) -> None:
    """Every request goes out with the access token, its account and the chat; a token that ran out is renewed first."""
    provider = call.args[0]
    if provider.api != "codex":
        return
    kept = config.env()  # read anew: another session may have renewed the tokens
    if not (access := kept.get(ACCESS)):
        raise RuntimeError(SIGN_IN)
    if claims(access)["exp"] < time.time() + 60:
        try:
            access = grant({"grant_type": "refresh_token", "refresh_token": kept[REFRESH]})
        except urllib.error.HTTPError:
            raise RuntimeError(SIGN_IN) from None
    account = claims(access)["https://api.openai.com/auth"]["chatgpt_account_id"]
    session = chat.meta.get("id", "a0lite")  # requests that name the same session find the prompt cached
    provider.headers = {"Authorization": f"Bearer {access}", "chatgpt-account-id": account, "session-id": session}


@before("extensions.llm.models")
async def models(call: Call) -> None:
    provider = call.args[0]
    if provider.api == "codex":
        with await asyncio.to_thread(llm.fetch, provider, f"/models?client_version={VERSION}") as response:
            call.result = sorted(model["slug"] for model in json.load(response)["models"])


@after("extensions.reasoning.modes")
def modes(call: Call) -> None:
    provider, model = llm.current()
    if provider.api in ("codex", "responses") and model == ASTRA:
        call.result["persistent"] = ("reasoning/experimental/persistent/deadline", "24h")


def part(piece: dict, role: str) -> dict:
    """A content part of a message the way the Responses API names it."""
    if piece["type"] == "image_url":
        return {"type": "input_image", "image_url": piece["image_url"]["url"]}
    return {"type": "output_text" if role == "assistant" else "input_text", "text": piece["text"]}


def items(messages: list[dict], replay: str = "", reasoning: str = "codex.reasoning") -> list[dict]:
    """The conversation behind its system prompt as input of the Responses API."""
    found = []
    for message in messages:
        role, content, calls = message["role"], message.get("content") or "", message.get("tool_calls") or []
        extras = message.get("_extras", {})
        if replay and replay in extras:
            found.extend(extras[replay])
            continue
        found += extras.get(reasoning, [])  # ahead of the calls it led to
        if role == "tool":
            found.append({"type": "function_call_output", "call_id": message["tool_call_id"], "output": content})
        elif role != "system" and content:
            parts = [{"type": "text", "text": content}] if isinstance(content, str) else content
            found.append({"role": role, "content": [part(piece, role) for piece in parts]})
        for call in calls:
            found.append({"type": "function_call", "call_id": call["id"], **call["function"]})
    return found


def persistent(body: dict) -> bool:
    """Check the stateless HTTP contract before starting a potentially day-long turn."""
    reasoning = body["reasoning"]
    if reasoning.get("effort") == "persistent":
        raise ValueError(f"Select {ASTRA} and run /reasoning persistent instead of setting effort to persistent.")
    mode = reasoning.get("experimental", {}).get("persistent")
    if mode is None:
        return False
    if body["model"] != ASTRA or not isinstance(mode, dict) or mode.get("deadline") != "24h":
        raise ValueError(f'Persistent reasoning requires {ASTRA} and deadline "24h".')
    if reasoning.get("effort") is not None or "reasoning_effort" in body:
        raise ValueError("Persistent reasoning cannot use effort. Run /reasoning persistent to clear it.")
    if "conversation" in body or "truncation" in body or body.get("multi_agent", {}).get("enabled"):
        raise ValueError("Persistent reasoning cannot use conversation, truncation or multi_agent.")
    if "input" in body or "previous_response_id" in body:
        raise ValueError("Persistent reasoning needs A0 Lite to supply the full input history.")
    if body["store"] or not body["stream"] or body.get("background"):
        raise ValueError("Persistent reasoning in A0 Lite requires stateless foreground streaming.")
    return True


async def stream(provider: llm.Provider, body: dict, persistent: bool):
    """Don't retry an accepted persistent run, or mistake a refused clock for a lack of function calling."""
    options = {"timeout": 24 * 3600 + llm.TIMEOUT} if persistent else {}
    started = False
    try:
        async for event in llm.events(provider, "/responses", body, **options):
            started = True
            kind, response = event.get("type"), event.get("response") or {}
            if error := event if kind == "error" else response.get("error"):
                raise RuntimeError(f"{provider.name}: {error.get('message') or error}")
            if persistent and kind in ("response.incomplete", "response.failed"):
                reason = (response.get("incomplete_details") or {}).get("reason") or kind
                raise ValueError(f"{provider.name}: persistent response did not finish: {reason}")
            yield event
            if kind == "response.completed":
                return
        if persistent:
            raise ValueError(f"{provider.name}: persistent response ended before completion")
    except llm.LOST as error:
        if not persistent or not started:
            raise
        raise ValueError(f"{provider.name}: persistent response interrupted: {error}") from error
    except RuntimeError as error:
        if not persistent:
            raise
        raise ValueError(str(error)) from error


async def responses(provider: llm.Provider, model: str, messages: list[dict], on_text, tools) -> dict:
    """Stream POST /responses. Persistent turns replay the exact output, including the original UTC cutoff."""
    llm.usage.clear()
    body = {"model": model, "stream": True, "store": False, "include": ["reasoning.encrypted_content"], **provider.body}
    body["reasoning"] = {"summary": "auto", **body.get("reasoning", {})}
    functions = [{"type": "function", **tool["function"]} for tool in tools or []]
    replay = ""
    if persistent(body):
        replay = f"codex.output.{provider.name}"
        if "reasoning.encrypted_content" not in body["include"]:
            body["include"] = [*body["include"], "reasoning.encrypted_content"]
        hosted = [tool for tool in body.get("tools", []) if tool["type"] != "clock"]
        body["tools"] = [*functions, *hosted, {"type": "clock"}]
    elif functions:
        body.setdefault("tools", functions)
    system = "\n\n".join(message["content"] for message in messages if message["role"] == "system")
    kept = "codex.reasoning" if provider.api == "codex" else f"codex.reasoning.{provider.name}"
    history = items(messages, replay, kept)
    if system and "instructions" not in body:  # GPT-6.2+ appends instructions after the cacheable input
        history.insert(0, {"role": "developer", "content": system})
    body.setdefault("input", history)
    reply, output = {"role": "assistant", "content": ""}, []
    async for event in stream(provider, body, bool(replay)):
        kind, item, response = event.get("type"), event.get("item") or {}, event.get("response") or {}
        text = event["delta"] if kind == "response.output_text.delta" else ""
        if text := text if reply["content"] else text.lstrip():  # a reply does not start with white space
            reply["content"] += text
            on_text(text)
        if kind == "response.output_item.added" and item["type"] == "function_call":
            llm.calling()
        if kind == "response.output_item.done":
            output.append(item)
        if kind == "response.completed":
            output = response.get("output") or output
        if counted := response.get("usage"):
            tokens = counted["input_tokens"], counted["output_tokens"], counted["total_tokens"]
            llm.usage.update(zip(("prompt_tokens", "completion_tokens", "total_tokens"), tokens))
            llm.usage["prompt_tokens_details"] = counted.get("input_tokens_details")
    if not reply["content"]:  # a backend may send the text only in the final output
        parts = (part for item in output if item["type"] == "message" for part in item["content"])
        if text := "".join(part["text"] for part in parts if part["type"] == "output_text").lstrip():
            reply["content"] = text
            on_text(text)
    reasoning = [item for item in output if item["type"] == "reasoning"]
    for item in output:
        if item["type"] == "function_call":
            function = {"name": item["name"], "arguments": item["arguments"]}
            reply.setdefault("tool_calls", []).append({"id": item["call_id"], "type": "function", "function": function})
    if replay:
        if not reply["content"] and not reply.get("tool_calls"):
            raise ValueError(f"{provider.name}: persistent response finished without text or a function call")
        if output:
            reply["_extras"] = {replay: output}
    elif reasoning and "tool_calls" in reply:
        reply["_extras"] = {kept: reasoning}
    return llm.thought(reply, "\n\n".join(piece.get("text", "") for item in reasoning for piece in item.get("summary") or []))


llm.PRESETS["codex"] = PRESET
llm.PRESETS["responses"] = RESPONSES
llm.APIS["codex"] = llm.APIS["responses"] = responses
