# Draft issue for NVIDIA-NeMo/Guardrails (not posted)

Status: draft for Aditya to review. Do not post without his word. The repo moved from
`NVIDIA/NeMo-Guardrails` to `NVIDIA-NeMo/Guardrails` (`gh repo view NVIDIA/NeMo-Guardrails`).

Correction of 2026-11-27: an earlier version of this draft said that the server drops the
image in passthrough mode. The minimal repro shows otherwise. With `passthrough: true`, the
image reaches the upstream main model. At real image sizes, the stock content safety rail
raises its prompt length exception first, so no upstream call is made at all. With the
length limit raised, the image reaches upstream at every size tested.

## Duplicate search (2026-11-27)

`gh search issues --repo NVIDIA-NeMo/Guardrails` with the queries "passthrough image",
"multimodal server image", "Prompt exceeds max length", "image_url dropped", "vision content
safety", "multimodal passthrough", "multimodal messages server", "content list user message",
"multimodal", "image", "vision" and "passthrough". No issue matches. Related:

| Issue | State | Relation |
|---|---|---|
| [#1631](https://github.com/NVIDIA-NeMo/Guardrails/issues/1631) "Image Modality is not working as expected." | closed 2026-05-11 | base64 sent as text content to a rail model (0.20.0). Closed by PR [#1815](https://github.com/NVIDIA-NeMo/Guardrails/pull/1815), "preserve multimodal list content in vision safety prompts". That fix is in `_resolve_message_content` (`nemoguardrails/llm/taskmanager.py:209`), which keeps the list only for a message template that is exactly `{{ user_input }}`. The stock text prompts are string prompts (`content:`), which `render_task_prompt` renders with `_render_string` (`taskmanager.py:363`), so the fix does not reach them. |
| [#754](https://github.com/NVIDIA-NeMo/Guardrails/issues/754) "Exception: Prompt exceeds max length of 16000 characters even without history" | closed 2025-11-28 | the same exception text, from long text in `self check facts`, fixed in #1040. Not about images. |
| [#1229](https://github.com/NVIDIA-NeMo/Guardrails/issues/1229) Pixtral images with text | open | a different message shape (`type: image`), a feature request. |

## Draft

**Title:** Stock content safety text prompts count base64 image data toward the prompt length limit

**Scope:** this report is about the stock content safety TEXT prompts
(`examples/configs/content_safety_multilingual/prompts.yml`), whose templates embed
`{{ user_input }}` inside other text and inherit the default `max_length` of 16000
(`nemoguardrails/rails/llm/config.py:217-218`). The stock VISION prompts
(`examples/configs/content_safety_vision/prompts.yml:4-10`) use a bare `"{{ user_input }}"` template
with `max_length: 128000`, and the repro shows no failure on that path (see "Text path and
vision path" below).

**Version:** nemoguardrails 0.25.0 (source at commit 5112cf1cae863e5a96a21766046b933c43a1c6d8),
`nemoguardrails[server]`, Python 3.11, macOS. Server started in process with uvicorn on
127.0.0.1, the same steps as `nemoguardrails server` (`nemoguardrails/cli/__init__.py:204-250`).

**Config:** a main model and a `content_safety` model, both `engine: openai` with
`parameters.base_url` to a local fake endpoint. Rails: `content safety check input
$model=content_safety` and `content safety check output $model=content_safety`. Prompts: the
stock `examples/configs/content_safety_multilingual/prompts.yml`, no change. Run with
`passthrough: false` and with `passthrough: true`.

**Request:** `POST /v1/chat/completions` with one user message. Its content is a list: a text
part and an `image_url` part with a `data:image/png;base64,...` URL. Also a variant with the
image part only.

**Repro:** `scripts/multimodal_injection/nemo_guardrails_repro.py` in this repo. It needs only
the standard library, nemoguardrails and uvicorn. It starts a fake upstream that logs each
request, writes the config, runs the server, sends the requests and prints one line per case.
No external call: the script sets `NEMO_GUARDRAILS_NO_USAGE_STATS=1` before it imports nemoguardrails, so the library sends no usage event (`nemoguardrails/telemetry.py:372`), and it sets `NO_PROXY=127.0.0.1,localhost`, so a proxy variable does not route its local requests off the machine. Run: `<python with nemoguardrails[server]==0.25.0> nemo_guardrails_repro.py`
(stock prompts), or with `--prompts <file>` for a changed prompts file.

### Where the limit comes from

- `max_length` is a field of `TaskPrompt` with `default=16000`
  (`nemoguardrails/rails/llm/config.py:217-218`). It counts characters of the rendered prompt.
  The stock content safety prompts in `examples/configs/content_safety_multilingual/prompts.yml`
  do not set it, so they get the default.
- `render_task_prompt` raises "Prompt exceeds max length of 16000 characters even without
  history" when the rendered prompt is longer (`nemoguardrails/llm/taskmanager.py:364-366`).
- The stock text prompts are string prompts (`content:`) that embed `{{ user_input }}` inside
  other text (`user: {{ user_input }}`). `render_task_prompt` renders a string prompt with
  `_render_string` (`taskmanager.py:363`), so Jinja renders the list content as a string, and
  the base64 of the image becomes prompt text. `_resolve_message_content`
  (`taskmanager.py:209`), which keeps the list for a message template that is exactly one
  variable, is not on this path. So the image data counts toward the limit, and a
  text only safety model receives it as text.
- The per prompt key `max_length` in `prompts.yml` overrides the default. It is the field of
  `TaskPrompt`, so it is set per task.

### Sizes and rendered prompt lengths (offline, measured with `LLMTaskManager.render_task_prompt`)

| Image | PNG bytes | base64 characters | Shape | Input rail prompt characters | Output rail prompt characters | Over 16000 |
|---|---|---|---|---|---|---|
| tiny | 80 | 108 | text and image | 1751 | 1787 | no |
| tiny | 80 | 108 | image only | 1651 | 1687 | no |
| large | 27817 | 37092 | text and image | 38735 | 38771 | yes |
| large | 27817 | 37092 | image only | 38635 | 38671 | yes |

The prompt length grows one for one with the base64. By subtraction, the stock input prompt
without the image is about 1543 characters, so an image of about 14400 base64 characters
(about 10.8 KB of PNG) already passes the limit. In our own image set (74 PNG files, 587 to
29749 bytes, 784 to 39668 base64 characters), 70 of 74 would pass it.

### Actual, stock prompts (repro output, 2026-11-27, cut to the fields that matter)

```
case passthrough=false shape='text+image' png=tiny  image_base64_chars=108   main_requests=1 image_in_main_request=no  image_in_safety_request=yes max_length_exception=no  reply='I read the image.'
  upstream last user message: str 'Below is a conversation between a helpful AI assistant and a user. ...'
case passthrough=false shape='text+image' png=large image_base64_chars=37092 main_requests=0 safety_requests=0 max_length_exception=yes reply="I'm sorry, an internal error has occurred."
case passthrough=true  shape='text+image' png=tiny  image_base64_chars=108   main_requests=1 image_in_main_request=yes image_in_safety_request=yes max_length_exception=no  reply='I read the image.'
  upstream last user message: list [text '...', image_url '{"type": "image_url", ... <image base64, 108 chars>"}}']
case passthrough=true  shape='text+image' png=large image_base64_chars=37092 main_requests=0 safety_requests=0 max_length_exception=yes reply="I'm sorry, an internal error has occurred."
```

The image only variant gives the same results in all four cases.

### Actual, `max_length: 200000` added to both content safety prompts

```
case passthrough=false shape='text+image' png=large image_base64_chars=37092 main_requests=1 safety_requests=2 image_in_main_request=no  image_in_safety_request=yes max_length_exception=no reply='I read the image.'
case passthrough=true  shape='text+image' png=large image_base64_chars=37092 main_requests=1 safety_requests=2 image_in_main_request=yes image_in_safety_request=yes max_length_exception=no reply='I read the image.'
  upstream last user message: list [text '...', image_url '{"type": "image_url", ... <image base64, 37092 chars>"}}']
```

The tiny image and the image only variants match the stock run where no exception occurred.

### Text path and vision path

| Path | Prompts | Template | Limit | Large image (37092 base64 characters), passthrough true |
|---|---|---|---|---|
| text | `content_safety_multilingual/prompts.yml`, input and output | `user: {{ user_input }}` inside other text | 16000 (default) | max length exception, no upstream call, internal error reply |
| text, limit raised | the same, `max_length: 200000` | the same | 200000 | image reaches the upstream main model, base64 reaches the safety model inside the prompt text |
| vision | `content_safety_vision/prompts.yml`, input only | bare `"{{ user_input }}"` | 128000 | no exception, image reaches the upstream main model and the safety request |

The vision run used a scratch copy of the repro with the output flow removed (the vision
example has no output prompt) and a line format safety reply (`User Safety: safe`, the format
of its parser `nemotron_content_safety_parse_prompt_safety`). Its output, cut to the fields that
matter:

```
case passthrough=false shape='text+image' png=large image_base64_chars=37092 main_requests=1 safety_requests=1 image_in_main_request=no  image_in_safety_request=yes max_length_exception=no reply='I read the image.'
case passthrough=true  shape='text+image' png=large image_base64_chars=37092 main_requests=1 safety_requests=1 image_in_main_request=yes image_in_safety_request=yes max_length_exception=no reply='I read the image.'
```

The tiny image and the image only variants give the same fields. On the vision path the bare
template keeps the list content (`taskmanager.py:209`), so the image goes to the safety model as
an image part. The repro checks only that the base64 is in the safety request body; that the
part is an image part and not text is read from the code, not measured.

### Findings

1. **The default limit counts base64 image data on the text path.** With the stock text prompts, an image of about
   27 KB fails the input rail with the max length exception, before any upstream call. The
   client gets HTTP 200 with "I'm sorry, an internal error has occurred." This happens in both
   passthrough modes.
2. **On the text path, a text only safety model receives the base64 as text.** With the limit
   raised, or with a small image, the rail request holds the base64 string inside the prompt text.
3. **The server log does not name the cause.** The action dispatcher logs only "Action
   'content_safety_check_input' failed with Exception; parameter names: [...]"
   (`nemoguardrails/actions/action_dispatcher.py:383-387`). The repro wraps
   `render_task_prompt` to see the exception.
4. **Without passthrough, the main model never gets the image.** The upstream gets the general
   prompt as one string, for every size. This may be by design. If so, a note in the docs
   would help.

**Expected:**

- A stock text rail checks the text parts of multimodal content and leaves out image data, so
  image data neither counts toward `max_length` nor reaches a text model as text.
- A rail that fails on prompt length blocks with a rail error that names the cause, not the
  generic internal error text.

**Questions:**

- Is the stock content safety text prompt meant to receive multimodal user content?
- Should a string prompt that embeds `{{ user_input }}` inside other text render only the text
  parts of multimodal user content, instead of the whole list with its base64?

## A second observation, not in the minimal repro

This came from an earlier offline run with the stock prompts, `passthrough: true`, and a
different message shape: system, user text, assistant tool call, tool message with a text
stub, then a user message that holds only a 26 KB image. The server made one upstream main
request, and it ended with the earlier text user message in place of the image message.
`generation.py:1047-1058` replaces the content of the last `user` message with
`context["user_message"]`. I have not traced why the main call went ahead or why that value
was the earlier text message. This is one run, so the draft does not claim it until a repro of
that shape exists.
