# TerminallyLazy plugins

## Purpose

Optional plugins bundled with this fork. Keep the author and plugin names stable so a closer installation overrides the bundled copy.

## Ownership

`prompt_suggestion/` owns the opt-in follow-up preview, its prediction prompt and its [user guide](prompt_suggestion/README.md).

## Local Contracts

- Off by default. After a successful interactive turn, make at most one tool-free request using the active model, the prediction instruction and bounded user and answer text. Never include separate attachments or tool results. Skip prediction with persistent reasoning: a preview must not start another long run or enable a hosted clock.
- Only preview in an idle, empty composer. Tab edits, Esc dismisses. Never submit or persist a preview. Discard stale or failed requests without exposing provider errors.

## Verification

Run `uv run python -m unittest tests.test_suggestion` from the repository root.
