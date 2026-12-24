# Playing on a ChatGPT plan

OpenAI's own "Sign in with ChatGPT" for apps that run on the user's computer
([docs](https://developers.openai.com/siwc/token-sharing-open-source), read 2026-12-24). Plus and Pro.
Code: `harness/chatgpt.py`, `chatgpt_stack` in `app/stacks.py`.

**Not yet tried with a real account.** Everything below is tested against a stand-in for OpenAI.

## For the player

1. Start screen: «Продовжити з ChatGPT». The browser opens; sign in and allow the use of the plan.
2. Back in the window choose a model and press «Грати». The next start does not ask to sign in again.

The plan's limit is shared with ChatGPT itself: <https://chatgpt.com/settings/usage>. When it ends, the
turn stops with a message; the game never moves to a paid model by itself. «Вийти з ChatGPT» ends the
session at OpenAI and removes the tokens from this computer.

From the source folder, after one sign-in in the window: `python -m app --chatgpt [--writer MODEL]`.

## Who does what

| | with an OpenRouter key | without one |
|---|---|---|
| narration, characters, suggestions | the chosen plan model | the chosen plan model |
| judgments, extraction, translation | the cheap OpenRouter models, within the budget | the plan's small model (the first `luna`, `mini` or `nano` in its list) |

The writers have no fallback and no fast-lane timeout: a paid replacement would be a surprise, and an
abandoned call would still be counted against the plan.

## What is kept

`chatgpt.json` in the app's folder (git-ignored, owner-only where the system supports it): the client
id OpenAI issued to this copy of the game, this computer's random id, the e-mail, access and refresh
tokens. They are never logged or shown. The ID token's signature, issuer, audience, expiry and nonce
are checked at sign-in; it is not kept.

## Limits of the route

`store: false`, `stream: true`, system text goes to `instructions`; no temperature, no output length
limit, no JSON schema (not documented). The lowest reasoning effort the model lists is asked for; a
model that refuses the field is asked without it.
