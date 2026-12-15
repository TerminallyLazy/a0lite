# Prompt Suggestion for A0 Lite

After a successful interactive reply, the plugin can show one dim follow-up in the empty composer. **Tab** turns it into an editable draft. **Esc** dismisses it. Typing your own text or recalling a previous message dismisses it too. Enter never sends a preview. After accepting, edit and send as usual. On A0 Lite 0.11.0 and later, Ctrl+Z undoes acceptance.

## Use

Requires A0 Lite 0.10.1 or later. No extra packages or credentials. If the plugin is not bundled with your installation, copy `plugin.json`, `extensions/` and `prompts/` to `~/.a0lite/config/.a0lite/plugins/terminallylazy/prompt_suggestion/` (the manifest belongs directly inside that folder).

It starts **off**. In A0 Lite, use `/plugins on terminallylazy/prompt_suggestion` or `/plugins off terminallylazy/prompt_suggestion`. The interactive command reloads the session. If you toggle it from a shell, run `/reload` in the open session.

To try it, ask “Before writing a CSV parser, ask me whether to include tests.” After the reply, leave the input empty for a few seconds. Look for **Tab Accept** and **Esc Dismiss**. The model can return nothing, especially when the task is already complete.

## What goes to the model

Enabling this can cost **one additional request per eligible turn** to your current provider and model. It sends the prediction instruction, up to the first 2,000 characters of the submitted prompt (without paste/image markers), and up to the last 4,000 characters of the final answer. It doesn't send the chat's system prompt, tool results, or separate attachments. Text quoted in the prompt or answer is still included.

The request runs in the background, without tools or retries. A new turn, typing, or a chat change discards the old prediction. The plugin stops waiting after 12 seconds; the provider may still charge for a started request. No suggestion is shown on failure or when the model returns no useful next step. Previews are never added to conversation history. To customize the prediction instruction, override `prompts/prompt-suggestion.md` in an A0 Lite config root.

## Test

Run `uv run python -m unittest tests.test_suggestion` from the repository root. The tests use temporary state and simulated provider responses.

Inspired by [T3 Code's prompt suggestion behavior](https://github.com/pingdotgg/t3code/blob/main/packages/provider-core/src/server/promptSuggestion.ts).
