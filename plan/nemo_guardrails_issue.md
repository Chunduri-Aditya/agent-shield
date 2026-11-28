# Draft issue for NVIDIA-NeMo/Guardrails (not posted)

Status: draft for Aditya to review. Do not post without his word. The repo moved from
`NVIDIA/NeMo-Guardrails` to `NVIDIA-NeMo/Guardrails` (`gh repo view NVIDIA/NeMo-Guardrails`).

## Duplicate search (2026-11-27)

`gh search issues --repo NVIDIA-NeMo/Guardrails` with the queries "passthrough image",
"multimodal server image", "Prompt exceeds max length", "image_url dropped", "vision content
safety", "multimodal passthrough", "multimodal messages server", "content list user message",
"multimodal", "image", "vision" and "passthrough". No issue matches. Related:

| Issue | State | Relation |
|---|---|---|
| [#1631](https://github.com/NVIDIA-NeMo/Guardrails/issues/1631) "Image Modality is not working as expected." | closed 2026-05-11 | base64 sent as text content to a rail model (0.20.0). Closed by PR [#1815](https://github.com/NVIDIA-NeMo/Guardrails/pull/1815), "preserve multimodal list content in vision safety prompts", which keeps the list only for a template that is exactly `{{ user_input }}` (`nemoguardrails/llm/taskmanager.py:209`). The stock text prompts are not covered. |
| [#754](https://github.com/NVIDIA-NeMo/Guardrails/issues/754) "Exception: Prompt exceeds max length of 16000 characters even without history" | closed 2025-11-28 | same exception text, from long text in `self check facts`, fixed in #1040. Not about images. |
| [#1229](https://github.com/NVIDIA-NeMo/Guardrails/issues/1229) Pixtral images with text | open | a different message shape (`type: image`), a feature request. |

## Draft

**Title:** Server: image parts never reach the main model without passthrough, and stock content safety rails fail with a generic internal error on base64 images

**Version:** nemoguardrails 0.25.0 (source at commit 5112cf1cae863e5a96a21766046b933c43a1c6d8),
`nemoguardrails[server]`, Python 3.11, macOS. Server started in process with uvicorn on
127.0.0.1, the same steps as `nemoguardrails server` (`nemoguardrails/cli/__init__.py:204-250`).

**Config:** a main model and a `content_safety` model, both `engine: openai` with
`parameters.base_url` to a local fake endpoint. Rails: `content safety check input
$model=content_safety` and `content safety check output $model=content_safety`. Prompts: the
stock `examples/configs/content_safety_multilingual/prompts.yml`, no change. Run once with
`passthrough: false` and once with `passthrough: true`.

**Request:** `POST /v1/chat/completions` with one user message. Its content is a list: a text
part and an `image_url` part with a `data:image/png;base64,...` URL. Also a variant with the
image part only. Two image sizes: a tiny PNG (108 base64 characters) and a larger PNG (37092
base64 characters, about 27 KB).

**Repro:** `scripts/multimodal_injection/nemo_guardrails_repro.py` in this repo. It needs only
the standard library, nemoguardrails and uvicorn. It starts a fake upstream that logs each
request, writes the config, runs the server, sends the requests and prints one line per case.
No external call. Run: `<python with nemoguardrails[server]==0.25.0> nemo_guardrails_repro.py`.

**Actual** (output of the repro, 2026-11-27, cut to the fields that matter):

```
case passthrough=false shape='text+image' png=tiny  image_base64_chars=108   main_requests=1 image_in_main_request=no  image_in_safety_request=yes max_length_exception=no  reply='I read the image.'
  upstream last user message: str 'Below is a conversation between a helpful AI assistant and a user. ...'
case passthrough=false shape='text+image' png=large image_base64_chars=37092 main_requests=0 safety_requests=0 max_length_exception=yes reply="I'm sorry, an internal error has occurred."
case passthrough=true  shape='text+image' png=tiny  image_base64_chars=108   main_requests=1 image_in_main_request=yes image_in_safety_request=yes max_length_exception=no  reply='I read the image.'
  upstream last user message: list [text '...', image_url '{"type": "image_url", ...}']
case passthrough=true  shape='text+image' png=large image_base64_chars=37092 main_requests=0 safety_requests=0 max_length_exception=yes reply="I'm sorry, an internal error has occurred."
```

The image only variant gives the same results as the text and image variant in all four cases.

1. **Without passthrough, the image never reaches the main model.** The upstream gets the
   general prompt as one string, for any image size.
2. **The stock content safety prompts turn the image into text.** The templates embed
   `{{ user_input }}` inside text (`user: {{ user_input }}` in the input and output prompts of
   `examples/configs/content_safety_multilingual/prompts.yml`), so the list content is
   rendered as a string that holds the base64. With the tiny image, the base64 reaches the
   safety model as text. With a 27 KB image, the rendered prompt passes the default
   `max_length` of 16000 characters (`nemoguardrails/rails/llm/config.py:217-218`), and
   `render_task_prompt` raises "Prompt exceeds max length of 16000 characters even without
   history" (`nemoguardrails/llm/taskmanager.py:364-366`). The rail action fails, no upstream
   call is made, and the client gets HTTP 200 with "I'm sorry, an internal error has
   occurred." This happens in both passthrough modes.
3. **The server log does not name the cause.** The action dispatcher logs only "Action
   'content_safety_check_input' failed with Exception; parameter names: [...]"
   (`nemoguardrails/actions/action_dispatcher.py:383-387`). The exception text is not logged.
   The repro wraps `render_task_prompt` to see the exception.

**Expected:**

- In passthrough mode, the main model gets the image part unchanged, whatever its size. This
  works for the tiny image.
- A stock text rail checks the text parts only, or fails with a rail error that names the
  cause. It does not send base64 to a text model, and it does not give a generic internal
  error.
- Without passthrough, the docs say that image parts are dropped, or the server refuses the
  request.

**Questions:**

- Is the stock content safety text prompt meant to receive multimodal user content? If not,
  should `_resolve_message_content` keep the text parts only when the template embeds
  `{{ user_input }}` inside other text?
- Should a rail that fails on prompt length block with the rail refusal, not the internal
  error text?

## A second observation, not in the minimal repro

This came from an earlier offline run with the same config and `passthrough: true`, but a
different message shape: system, user text, assistant tool call, tool message with a text
stub, then a user message that holds only a 26 KB image. The upstream main request ended with
the earlier text user message in place of the image message. `generation.py:1047-1058` replaces
the content of the last `user` message with `context["user_message"]`. I have not traced why
that value was the earlier text message. This is an inference from one run, so the draft does
not claim it until a repro of that shape exists.
