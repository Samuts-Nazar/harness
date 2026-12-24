# Local model server (Gemma 4 26B-A4B, Unsloth build)

Measured 2026-10-28 on the RTX 3070 Laptop (8 GB): about 27 tokens/s generation on prose, 190–300 tokens/s prompt processing, VRAM about 6.6 GB.
Before starting: the 8 GB of VRAM hold one model. If the system's llama-server router (port 8081) has a model loaded, stop it first: `sudo systemctl stop llama-server` (start it again afterwards with `sudo systemctl start llama-server`). A stray server already on 8090 is stopped by killing its pid: `kill $(pgrep -f 'llama-server.*--port 8090')`.

Start (the Unsloth build of llama.cpp needs its own CUDA 13 libraries on `LD_LIBRARY_PATH`, otherwise it silently runs on the CPU at ~50 tokens/s prompt):

    CU=/home/cock/.unsloth/studio/unsloth_studio/lib/python3.13/site-packages/nvidia/cu13/lib
    G=$(ls /home/cock/1TB/AI/huggingface-cache/hub/models--SC117--gemma-4-26B-A4B-it-qat-heretic-GGUF/snapshots/*/gemma-4-26B-A4B-it-qat-heretic-UD-Q4_K_XL.gguf)
    LD_LIBRARY_PATH=$CU:/run/opengl-driver/lib /home/cock/.unsloth/llama.cpp/llama-server -m "$G" \
      --host 127.0.0.1 --port 8090 --parallel 2 --flash-attn on --no-context-shift -c 16384 \
      --ubatch-size 1120 --alias gemma-local --fit on --kv-unified --jinja \
      --spec-type ngram-mod --spec-ngram-mod-n-match 24 --spec-ngram-mod-n-min 48 --spec-ngram-mod-n-max 64 \
      --reasoning off --ctx-checkpoints 2

Parameters copied from the command Unsloth Studio itself used for this model (its log in `~/.unsloth/studio/logs/server/`). The nix `llama-server` also works but is slower here (about 18 tokens/s with `--n-cpu-moe 18`).

## Playing the game on it

With the server up (`curl -s http://127.0.0.1:8090/v1/models` lists `gemma-local`):

    nix develop --command python -m app --local [--local-url http://127.0.0.1:8090/v1/chat/completions] [--local-model gemma-local] [--local-timeout 120]

Every role (narrator, NPCs, extractor, typed judgments, assistant, reader) runs on that one model,
with no fallback model. Typed judgments go to it as an `LLMJudge` (JSON answers), not to a
hosted decision model. No OpenRouter key is read and nothing goes over the network (the canon store
is searched by full text only, without the hosted embedder). The cost is 0; `LocalProvider` never
calls the price check (`check_model` is unchanged for the hosted clients). One answer may take
`--local-timeout` seconds (default 120; the read timeout). A timed-out call is not retried and not
abandoned early (the hosted stack's 20 s fast-lane timeout is off): an abandoned call would keep
running in a server slot. Only a refused connection or a 5xx status is retried.
`LocalProvider` keeps at most 2 requests in flight (the server's `--parallel 2`), from any thread.

On this stack, as on the hosted one, the engine runs guided (`Engine(guided=True)`): what an NPC does is judged before the
line is written (`harness/move.py`), and answers are held to a JSON schema when the server takes one.
Why and how much it helps: `reports/weak_model.md`. The labelled moments run on a local server too:

    nix develop --command python -m harness.evalkit.moments --local --local-model gemma-local --workers 2

A game package (the file-package step): open the page, «Нова гра з файлу», pick the `.yaml`. The
package and the campaign stay on this machine (`campaigns/`, git-ignored).

Measured check (4 turns through `app.game.Game`): `experiments/local_live_check.py [PACKAGE] [OUT]`,
summary in `reports/local/SUMMARY.md`.

## PolyStrata (Windows, Linux)

[PolyStrata](https://github.com/simplexai-labs/PolyStrata) runs Gemma 4 26B-A4B and Qwen4-35B-A3B on an 8 GB
NVIDIA card. Its own figures for Gemma on an RTX 4070 Laptop: writes 85-104 tokens/s, reads prompts at about
2,150 tokens/s (llama.cpp here: 27 and 190-300). Not measured with this game yet. In its folder on Windows:

    START-HERE.bat --family gemma4 --model QAT-UD-Q4_K_XL

Then in the app: «Грати на своїй моделі», address http://127.0.0.1:8080. The app takes the loaded model from
`/v1/models`. Every request asks for no hidden thinking (`chat_template_kwargs.enable_thinking: false`): Qwen
there thinks at the highest level by default.
