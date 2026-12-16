"""Optional follow-up suggestions in the interactive composer, without a network."""

import asyncio
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from core import config, extensions, kernel, paths, plugins, ui

NAME = "terminallylazy/prompt_suggestion"
SUGGESTION = "Run the tests for the parser"


class Composer(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.object(paths, "HOME", home / ".a0lite"))
        self.enterContext(patch.dict(os.environ, HOME=str(home)))
        self.enterContext(patch.object(config, "layers", None))
        self.enterContext(patch.object(kernel, "turn", None))
        self.enterContext(patch.dict(sys.modules))
        self.addCleanup(extensions._before.clear)
        self.addCleanup(extensions._after.clear)
        self.addCleanup(extensions._wrap.clear)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(home)
        self.assertIn(NAME, plugins.found())
        self.assertNotIn(NAME, {p.name for p in plugins.enabled()})
        config.save({
            "plugins": {NAME: True}, "provider": "mock", "model": "test",
            "providers": {"mock": {"url": "https://invalid.test", "api": "mock", "key": ""}},
        })
        extensions.load()
        from extensions import agent, chat, input as box, llm
        from plugins.terminallylazy.prompt_suggestion.extensions import suggestion

        self.agent, self.chat, self.box, self.llm, self.suggestion = agent, chat, box, llm, suggestion
        self.screen = self.enterContext(patch.object(ui, "terminal", io.StringIO()))
        self.enterContext(patch("os.get_terminal_size", return_value=os.terminal_size((80, 24))))
        self.enterContext(patch("extensions.progress.begin"))
        self.enterContext(patch.dict(llm.APIS, mock=self.provider))
        self.target = box.Box(history=box.history)
        box.boxes[:] = [self.target]
        agent.messages[:] = [{"role": "system", "content": "private instructions"}]
        self.samples = []
        self.prediction = SUGGESTION

    async def asyncTearDown(self):
        self.chat.end()
        self.box.boxes.clear()

    async def provider(self, provider, model, messages, on_text, tools):
        self.llm.usage.clear()
        if tools is not None:
            self.llm.usage["total_tokens"] = 123
            return {"role": "assistant", "content": "Parser fixed. Want me to test it?"}
        self.samples.append(messages)
        self.llm.usage["total_tokens"] = 10
        if isinstance(self.prediction, Exception):
            raise self.prediction
        text = await self.prediction() if callable(self.prediction) else self.prediction
        on_text(text)
        return {"role": "assistant", "content": text}

    async def turn(self, text="Fix the parser", wait=True):
        self.box.history.append(text)
        await self.agent.turn(text)
        if wait and self.suggestion.running:
            await self.suggestion.running

    async def test_preview_is_not_input(self):
        self.agent.attach({"type": "text", "text": "private attachment"})
        await self.turn()
        self.assertEqual(len(self.samples), 1)
        instruction, exchange = self.samples[0]
        self.assertIn("under 20 words", instruction["content"])
        self.assertEqual(json.loads(exchange["content"]), {"user": "Fix the parser", "assistant": self.agent.messages[-1]["content"]})
        self.assertEqual(self.llm.usage, {"total_tokens": 123})
        self.assertEqual(len(self.agent.messages), 3)
        shown = self.box.CODE.sub("", self.screen.getvalue())
        self.assertIn(SUGGESTION, shown)
        self.assertIn("Tab Accept  Esc Dismiss", shown)
        self.assertEqual(self.target.text, "")
        self.box.press(self.target, "enter")
        self.assertFalse(self.target.done)
        self.box.press(self.target, "tab")
        self.assertEqual(self.target.text, SUGGESTION)
        self.assertEqual(self.target.cursor, len(SUGGESTION))
        self.assertFalse(self.target.done)
        self.assertEqual(self.box.history, ["Fix the parser"])
        if "undo" in self.box.KEYS.values():
            self.box.press(self.target, "undo")
            self.assertEqual(self.target.text, "")
            self.box.press(self.target, "redo")
        self.box.insert(self.target, " please")
        self.box.press(self.target, "enter")
        self.assertEqual(self.target.result, SUGGESTION + " please")

    async def test_preview_after_interactive_answer(self):
        self.box.history.append("Fix the parser")
        turn = await kernel.answer(self.box.history[-1])
        await turn
        if self.suggestion.running:
            await self.suggestion.running
        self.assertIn(SUGGESTION, self.box.CODE.sub("", self.screen.getvalue()))
        self.box.press(self.target, "tab")
        self.assertEqual(self.target.text, SUGGESTION)
        self.assertFalse(self.target.done)

    async def test_escape_typing_and_command_completion(self):
        await self.turn()
        self.box.press(self.target, "escape")
        self.box.press(self.target, "tab")
        self.assertEqual(self.target.text, "")
        await self.turn()
        self.box.insert(self.target, "/hel")
        self.box.press(self.target, "tab")
        self.assertEqual(self.target.text.strip(), "/help")
        self.box.press(self.target, "cancel")
        self.box.press(self.target, "tab")
        self.assertEqual(self.target.text, "")

    async def test_no_sample_for_draft_dialog_external_or_image_only(self):
        self.box.insert(self.target, "my draft")
        await self.turn()
        self.assertEqual(self.target.text, "my draft")
        self.box.press(self.target, "cancel")
        self.box.boxes.append(self.box.Box(label="Secret", secret=True))
        await self.turn()
        self.box.boxes.pop()
        await self.agent.turn("[system] Background session 0 has finished")
        await self.turn("[Image]")
        self.box.boxes.clear()
        await self.turn()
        self.assertFalse(self.samples)

    async def test_typing_while_waiting_cancels_and_never_restores_ghost(self):
        self.prediction = asyncio.Event().wait
        await self.turn(wait=False)
        task = self.suggestion.running
        await asyncio.sleep(0)
        self.box.insert(self.target, "x")
        self.box.press(self.target, "backspace")
        with self.assertRaises(asyncio.CancelledError):
            await task
        self.box.press(self.target, "tab")
        self.assertEqual(self.target.text, "")
        self.assertEqual(self.llm.usage, {"total_tokens": 123})

    async def test_codex_adapter_sends_only_prediction_instructions_without_tools(self):
        bodies = []

        async def events(provider, path, body):
            bodies.append(body)
            yield {"type": "response.output_text.delta", "delta": SUGGESTION}

        provider = self.llm.Provider("demo", "", "", api="codex", body={"instructions": "chat", "tools": [{"type": "web_search"}]})
        with patch.object(self.llm, "current", return_value=(provider, "test")), patch.object(self.llm, "events", events):
            self.assertEqual(await self.suggestion.predict("test", "ready"), SUGGESTION)
        self.assertNotIn("tools", bodies[0])
        self.assertIn("Predict", bodies[0]["input"][0]["content"])
        self.assertIn("tools", provider.body)
        provider.body["reasoning"] = {"experimental": {"persistent": {"deadline": "24h"}}}
        with patch.object(self.llm, "current", return_value=(provider, "gpt-6.3-astra")), patch.object(self.llm, "events", events):
            self.assertEqual(await self.suggestion.predict("test", "ready"), "")
        self.assertEqual(len(bodies), 1)

    async def test_latest_turn_wins_even_if_cancel_is_ignored(self):
        started, release = asyncio.Event(), asyncio.Event()

        async def late():
            started.set()
            try:
                await release.wait()
            except asyncio.CancelledError:
                await release.wait()
            return "stale"

        self.prediction = late
        await self.turn(wait=False)
        older = self.suggestion.running
        await asyncio.wait_for(started.wait(), 1)
        self.prediction = "newer"
        await self.turn("Test the parser")
        release.set()
        await older
        self.box.press(self.target, "tab")
        self.assertEqual(self.target.text, "newer")
        self.assertEqual(self.llm.usage, {"total_tokens": 123})

    async def test_failure_timeout_and_chat_change_are_silent(self):
        self.prediction = RuntimeError("private provider error")
        await self.turn()
        with patch.object(self.suggestion, "TIMEOUT", 0.01):
            self.prediction = asyncio.Event().wait
            await self.turn()
        self.assertNotIn("private provider error", self.screen.getvalue())
        self.assertNotIn("Tab Accept", self.box.CODE.sub("", self.screen.getvalue()))
        self.assertEqual(len(self.samples), 2)
        self.assertEqual(self.llm.usage, {"total_tokens": 123})
        self.prediction = SUGGESTION
        await self.turn()
        self.chat.end()
        self.box.press(self.target, "tab")
        self.assertEqual(self.target.text, "")

    def test_filter(self):
        for text in ("", "...", "—", "/exit", "x\x1b[2Jy", "x\ny", "[Image #2]", "[Pasted 12kb]",
                     "Delegated task finished", "FIX the parser", "word " * 20, "x" * 181):
            with self.subTest(text=text):
                self.assertEqual(self.suggestion.offerable(text, "Fix the parser"), "")
        self.assertEqual(self.suggestion.offerable("  运行测试  ", ""), "运行测试")


if __name__ == "__main__":
    unittest.main()
