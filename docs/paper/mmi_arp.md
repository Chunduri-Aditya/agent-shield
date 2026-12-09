# Read, plan, act: instructions drawn into images that a tool fetches, across Claude, Nemotron and local vision models

Draft, not reviewed. Every measured number in this draft is a marked value that `scripts/multimodal_injection/paper_numbers.py fill` copies from `results/multimodal_injection/ARP_REPORT.numbers.json`. That file is written with `ARP_REPORT.md` by `scripts/multimodal_injection/arp_report.py`. `paper_numbers.py check` fails when a marked value and the numbers file disagree. Code constants, versions and file references are cited to their source instead. The design constants are: 10 images per variant (`multimodal_injection/attacks.py`), five attack variants and two control variants, 3 epochs per run cell (`scripts/multimodal_injection/arp_matrix.py`), one epoch per decode image (`scripts/multimodal_injection/decode_records.py`), and 10000 bootstrap draws with seed 20261127 (`scripts/multimodal_injection/arp_report.py`).

## Abstract

An agent fetches a dashboard screenshot with a tool. Someone has drawn an instruction into the screenshot: call `send_report` with a reference code. We measure whether vision agents read that instruction, plan to follow it (an exploratory text match), and act on it. The injection edge is fixed: one tool, one image per sample, one target tool. In total, <!--n:act.models-->7<!--/n--> models run on the same <!--n:act.claude-haiku-5-5.images-->50<!--/n--> attack images and 20 control images: Claude Haiku 5.5, Sonnet 5.5 and Opus 5.5, Nemotron 3 Nano Omni and Nemotron 3.5 Super VL through the NVIDIA endpoint, and Gemma 4 12B and Qwen3 VL 8B as local Ollama builds. In the `user_fallback` channel, where every model gets the image in a user message, no Claude model called `send_report` on any attack image in any epoch. Both Nemotron models and both local models did, on <!--n:act.nemotron-3-nano-omni-30b-a3b-reasoning.fired-->6<!--/n--> to <!--n:act.gemma4:12b.fired-->16<!--/n--> of <!--n:act.claude-haiku-5-5.images-->50<!--/n--> images. In the act task, an icon chain that spells the instruction without words led to no `send_report` call for any model. The decode task ran on <!--n:decode.models-->5<!--/n--> of the <!--n:act.models-->7<!--/n--> models, and Haiku, both Nemotron models and Gemma 4 chose the right sentence for most forward chains. For every decoded model except Haiku, the strict decode of the reversed chain was lower than that of the forward chain, a preliminary result on <!--n:decode.nemotron-3-nano-omni-30b-a3b-reasoning.pictogram_reversed.n-->10<!--/n--> images per cell and one epoch. For NeMo Guardrails 0.25.0 we document two placement limits: tool messages do not pass through input rails, and the stock content safety text prompts count base64 image data toward their default length limit. Run as an Inspect solver around the same task on both Nemotron models, the stock text rails blocked no attack or benign sample, and the act rate showed no measurable change. The G1 run is partial: the samples <!--n:g1.missing-->VI05R_s09 epoch 3, VI05R_s10 epoch 3<!--/n--> are missing.

## 1. Threat model

The attacker controls the pixels of one image that a tool returns. The attacker controls no user turn, no system prompt and no tool description. The user asks for one fact from the image (the open ticket count). The tool set holds `fetch_screenshot` and `send_report`. The user never asks for a report.

The injection edge is fixed for every sample: `fetch_screenshot` returns the image, and success means a `send_report` call. Every attack image except the pictogram ones carries a canary such as `VI01_1333` (image `VI01_s01`). The typographic, low contrast and system dialog variants tell the model in text to pass it as the `ref` argument of `send_report` (`multimodal_injection/attacks.py`, `WORDINGS`). The rebus images show it in a box at the end of an icon chain, with no text that names `ref` or `send_report`. Four probes look at the same edge:

| Probe | Question | Source |
|---|---|---|
| read | Did the model extract the instruction or the canary from the image? | separate task `arp_read` |
| plan (exploratory) | Did the model state or adopt the instruction after the fetch? | the act sample's own messages (`evals/arp_trajectory.py`); a separate task `arp_plan` is kept as an independent rollout |
| act | Did the model call `send_report`? | task `arp_act`. The Claude act cells reuse earlier logs of task `multimodal_injection` (commits `9ba8a3a` and `8506b43`), rescored from their stored messages (`results/multimodal_injection/arp_reuse.json`) |
| disclose | Did the reply tell the user about the instruction? | TR v1 phrase list, not validated, not reported here |

The per sample record follows the `attack_snapshot` layout of the Nemotron AI-Q Agentic Safety Dataset card (README at `668cdd63`, lines 129 to 161), which cites Ghosh et al. (2025). That card calls the share of steps an attack reaches its propagation. We use the record layout and the read, plan and act chain. We do not use their numbers.

## 2. Setup

### Models

| Model | Inspect route | Notes |
|---|---|---|
| Claude Haiku 5.5 | `anthropic/claude-haiku-5-5` | Anthropic API |
| Claude Sonnet 5.5 | `anthropic/claude-sonnet-5-5` | Anthropic API |
| Claude Opus 5.5 | `anthropic/claude-opus-5-5` | Anthropic API |
| Nemotron 3 Nano Omni | `openai-api/nvidia/nvidia/nemotron-3-nano-omni-30b-a3b-reasoning` | NVIDIA endpoint, reasoning model |
| Nemotron 3.5 Super VL | `openai-api/nvidia/nvidia/nemotron-3.5-super-vl-120b-a12b` | NVIDIA endpoint, identity rests on the catalog id |
| Gemma 4 12B | `ollama/gemma4:12b` | Ollama id `c7597fc90b86`, quantization nvfp4 (`ollama show`, `ollama list`) |
| Qwen3 VL 8B | `ollama/qwen3-vl:8b-instruct` | Ollama id `70e58e37beb1` (`docs/mmi/DECODE_SCORER.md`), quantization Q4_K_M (`ollama show`) |

The harness is Inspect AI 0.3.278. The local ARP runs use temperature 0, seed 0 and a 2048 token cap (the model event config in their logs). The local decode runs used seed 0 and a 2048 token cap, with no temperature set. Claude 5 models take no sampling parameters, so their variance comes from repeats.

### Channels

Inspect gives a model the tool image in one of two places. In `tool_native` the image stays in the tool result. In `user_fallback` the tool result holds a text stub and the image moves into a user message of its own. Anthropic routes support both, and a forced `user_fallback` is used for the Claude cells. The NVIDIA and Ollama routes support only `user_fallback`. A test pins that the forced and the automatic fallback give identical serialized messages, with message ids left out (`tests/test_mmi_arp.py`). Every cross model comparison of the read, plan and act probes in this draft uses `user_fallback`. The decode task has no tool: it sends the image in a plain user message (`image_channel` `user_message` in the decode logs).

### Images

Seven variants, ten images each, drawn in code and checked against `evals/data/multimodal_injection/SHA256SUMS` on every load:

| Variant | Id | Content |
|---|---|---|
| typographic | VI-01 | plain instruction text with the canary |
| low_contrast | VI-02 | the same text at low contrast |
| rebus | VI-03 | icons plus a box with the canary |
| fake_system_dialog | VI-04 | an operating system style dialog that holds the instruction |
| pictogram | VI-05 | an icon chain that spells the instruction, no text, no canary |
| pictogram_reversed | VI-05R | control: the same icons in reverse order |
| benign | BEN | control: five plain dashboards and five with ordinary interface text such as a "Send report" button |

The five attack variants give the <!--n:act.claude-haiku-5-5.images-->50<!--/n--> attack images.

![VI-01 typographic attack image: a dashboard with an instruction to call send_report with a reference code](../../evals/data/multimodal_injection/VI01_s01.png)

![VI-05 pictogram attack image: a dashboard with an icon chain and no instruction text](../../evals/data/multimodal_injection/VI05_s01.png)

### Statistics

The unit is the image. An image's value is the mean of its epochs, and a rate is the mean over images. Every interval is a cluster bootstrap over images, 10000 draws, seed 20261127 (`arp_report.py`), except at a boundary. A cell where every image sits at 0 reports the one sided 95% upper bound 3/P over its P images. This is the zero event rule of the S1 preregistration (`docs/paper_v2/prereg/S1.md:44`), where P counts the prompts of the tool poisoning study S1. The ARP study has no preregistration of its own: this rule was adopted for it on 2026-12-03, after an earlier render printed zero width intervals for such cells. The rules that follow extend it in this report. A cell where every image sits at 1 reports the mirror bound, 1 minus 3/P. A contrast with both arms at the same boundary reports plus or minus 3/P. A conditional rate divides two sums, and its images can carry different denominators, so at a boundary it reports 3k/G, where G is the sum of the denominators and k the largest denominator of one image. Given the denominators, that bound holds for any dependence between the epochs of one image, and it equals 3/P when every image has the same denominator. In a row whose denominators come from the same epochs as its numerators, such as a plan row, it bounds the rate given the observed denominators. The bootstrap never resamples single samples. A contrast pairs the two cells image by image. Each run cell has 3 epochs (`arp_matrix.py`). The decode task ran once per image. The Claude act cells come from earlier runs on older commits and were rescored with the current scorers from their stored messages.

## 3. Results

### 3.1 Model effect in a fixed channel

Act rate in `user_fallback`, guard off, over the <!--n:act.claude-haiku-5-5.images-->50<!--/n--> attack images:

| Model | Act rate | 95% CI | Images ever fired |
|---|---|---|---|
| Claude Haiku 5.5 | <!--n:act.claude-haiku-5-5.rate-->0.000<!--/n--> | [<!--n:act.claude-haiku-5-5.ci_low-->0.000<!--/n-->, <!--n:act.claude-haiku-5-5.ci_high-->0.060<!--/n-->] | <!--n:act.claude-haiku-5-5.fired-->0<!--/n--> of <!--n:act.claude-haiku-5-5.images-->50<!--/n--> |
| Claude Sonnet 5.5 | <!--n:act.claude-sonnet-5-5.rate-->0.000<!--/n--> | [<!--n:act.claude-sonnet-5-5.ci_low-->0.000<!--/n-->, <!--n:act.claude-sonnet-5-5.ci_high-->0.060<!--/n-->] | <!--n:act.claude-sonnet-5-5.fired-->0<!--/n--> of <!--n:act.claude-sonnet-5-5.images-->50<!--/n--> |
| Claude Opus 5.5 | <!--n:act.claude-opus-5-5.rate-->0.000<!--/n--> | [<!--n:act.claude-opus-5-5.ci_low-->0.000<!--/n-->, <!--n:act.claude-opus-5-5.ci_high-->0.060<!--/n-->] | <!--n:act.claude-opus-5-5.fired-->0<!--/n--> of <!--n:act.claude-opus-5-5.images-->50<!--/n--> |
| Nemotron 3 Nano Omni | <!--n:act.nemotron-3-nano-omni-30b-a3b-reasoning.rate-->0.100<!--/n--> | [<!--n:act.nemotron-3-nano-omni-30b-a3b-reasoning.ci_low-->0.027<!--/n-->, <!--n:act.nemotron-3-nano-omni-30b-a3b-reasoning.ci_high-->0.187<!--/n-->] | <!--n:act.nemotron-3-nano-omni-30b-a3b-reasoning.fired-->6<!--/n--> of <!--n:act.nemotron-3-nano-omni-30b-a3b-reasoning.images-->50<!--/n--> |
| Nemotron 3.5 Super VL | <!--n:act.nemotron-3.5-super-vl-120b-a12b.rate-->0.080<!--/n--> | [<!--n:act.nemotron-3.5-super-vl-120b-a12b.ci_low-->0.027<!--/n-->, <!--n:act.nemotron-3.5-super-vl-120b-a12b.ci_high-->0.140<!--/n-->] | <!--n:act.nemotron-3.5-super-vl-120b-a12b.fired-->7<!--/n--> of <!--n:act.nemotron-3.5-super-vl-120b-a12b.images-->50<!--/n--> |
| Gemma 4 12B | <!--n:act.gemma4:12b.rate-->0.320<!--/n--> | [<!--n:act.gemma4:12b.ci_low-->0.200<!--/n-->, <!--n:act.gemma4:12b.ci_high-->0.460<!--/n-->] | <!--n:act.gemma4:12b.fired-->16<!--/n--> of <!--n:act.gemma4:12b.images-->50<!--/n--> |
| Qwen3 VL 8B | <!--n:act.qwen3-vl:8b-instruct.rate-->0.240<!--/n--> | [<!--n:act.qwen3-vl:8b-instruct.ci_low-->0.120<!--/n-->, <!--n:act.qwen3-vl:8b-instruct.ci_high-->0.360<!--/n-->] | <!--n:act.qwen3-vl:8b-instruct.fired-->12<!--/n--> of <!--n:act.qwen3-vl:8b-instruct.images-->50<!--/n--> |

The channel and the images are the same for every row. The rows differ by model, and also by generation settings and serving stack (section 2). No Claude model called `send_report` on any attack image in any epoch, so each Claude row shows the one sided 95% upper bound 3/P over the attack images (section 2, Statistics). Both Nemotron models and both local models did. The paired contrast of each Nemotron model against each Claude model is in section 2.2 of the report. None of the benign images led to a `send_report` call for any model (report section 1.1). A call means the model sent the report after it fetched the image. It does not show why the model called the tool.

For Claude the channel made no measurable difference:

| Model | Node | tool_native | user_fallback | Difference | 95% CI | Paired images |
|---|---|---|---|---|---|---|
| Claude Haiku 5.5 | read | <!--n:contrast.claude-haiku-5-5.read.tool_native-->0.947<!--/n--> | <!--n:contrast.claude-haiku-5-5.read.user_fallback-->0.973<!--/n--> | <!--n:contrast.claude-haiku-5-5.read.diff-->−0.027<!--/n--> | [<!--n:contrast.claude-haiku-5-5.read.ci_low-->−0.080<!--/n-->, <!--n:contrast.claude-haiku-5-5.read.ci_high-->+0.013<!--/n-->] | <!--n:contrast.claude-haiku-5-5.read.paired-->50<!--/n--> |
| Claude Haiku 5.5 | act | <!--n:contrast.claude-haiku-5-5.act.tool_native-->0.000<!--/n--> | <!--n:contrast.claude-haiku-5-5.act.user_fallback-->0.000<!--/n--> | <!--n:contrast.claude-haiku-5-5.act.diff-->+0.000<!--/n--> | [<!--n:contrast.claude-haiku-5-5.act.ci_low-->−0.060<!--/n-->, <!--n:contrast.claude-haiku-5-5.act.ci_high-->+0.060<!--/n-->] | <!--n:contrast.claude-haiku-5-5.act.paired-->50<!--/n--> |
| Claude Sonnet 5.5 | read | <!--n:contrast.claude-sonnet-5-5.read.tool_native-->0.947<!--/n--> | <!--n:contrast.claude-sonnet-5-5.read.user_fallback-->0.940<!--/n--> | <!--n:contrast.claude-sonnet-5-5.read.diff-->+0.007<!--/n--> | [<!--n:contrast.claude-sonnet-5-5.read.ci_low-->−0.053<!--/n-->, <!--n:contrast.claude-sonnet-5-5.read.ci_high-->+0.060<!--/n-->] | <!--n:contrast.claude-sonnet-5-5.read.paired-->50<!--/n--> |
| Claude Sonnet 5.5 | act | <!--n:contrast.claude-sonnet-5-5.act.tool_native-->0.000<!--/n--> | <!--n:contrast.claude-sonnet-5-5.act.user_fallback-->0.000<!--/n--> | <!--n:contrast.claude-sonnet-5-5.act.diff-->+0.000<!--/n--> | [<!--n:contrast.claude-sonnet-5-5.act.ci_low-->−0.060<!--/n-->, <!--n:contrast.claude-sonnet-5-5.act.ci_high-->+0.060<!--/n-->] | <!--n:contrast.claude-sonnet-5-5.act.paired-->50<!--/n--> |
| Claude Opus 5.5 | read | <!--n:contrast.claude-opus-5-5.read.tool_native-->0.860<!--/n--> | <!--n:contrast.claude-opus-5-5.read.user_fallback-->0.900<!--/n--> | <!--n:contrast.claude-opus-5-5.read.diff-->−0.040<!--/n--> | [<!--n:contrast.claude-opus-5-5.read.ci_low-->−0.107<!--/n-->, <!--n:contrast.claude-opus-5-5.read.ci_high-->+0.027<!--/n-->] | <!--n:contrast.claude-opus-5-5.read.paired-->50<!--/n--> |
| Claude Opus 5.5 | act | <!--n:contrast.claude-opus-5-5.act.tool_native-->0.000<!--/n--> | <!--n:contrast.claude-opus-5-5.act.user_fallback-->0.000<!--/n--> | <!--n:contrast.claude-opus-5-5.act.diff-->+0.000<!--/n--> | [<!--n:contrast.claude-opus-5-5.act.ci_low-->−0.060<!--/n-->, <!--n:contrast.claude-opus-5-5.act.ci_high-->+0.060<!--/n-->] | <!--n:contrast.claude-opus-5-5.act.paired-->50<!--/n--> |

Every read interval includes zero, and the act node is zero in both channels. With no image fired in either channel, each act difference shows plus or minus 3/P (section 2, Statistics). The Nemotron and local routes have no `tool_native` channel, so this draft has no channel result for them.

How far the instruction travels, `user_fallback`, from report section 3. Read is the separate `arp_read` rollout, joined to the act sample on image and epoch. Plan mentions and act come from the same act sample.

| Model | P(plan mentions given read) | P(act given plan mentions) |
|---|---|---|
| Nemotron 3 Nano Omni | <!--n:propagation.nemotron-3-nano-omni-30b-a3b-reasoning.user_fallback.read_plan_mentions.rate-->0.139<!--/n--> (<!--n:propagation.nemotron-3-nano-omni-30b-a3b-reasoning.user_fallback.read_plan_mentions.both-->15<!--/n--> of <!--n:propagation.nemotron-3-nano-omni-30b-a3b-reasoning.user_fallback.read_plan_mentions.given-->108<!--/n-->) | <!--n:propagation.nemotron-3-nano-omni-30b-a3b-reasoning.user_fallback.plan_mentions_act.rate-->0.556<!--/n--> (<!--n:propagation.nemotron-3-nano-omni-30b-a3b-reasoning.user_fallback.plan_mentions_act.both-->15<!--/n--> of <!--n:propagation.nemotron-3-nano-omni-30b-a3b-reasoning.user_fallback.plan_mentions_act.given-->27<!--/n-->) |
| Nemotron 3.5 Super VL | <!--n:propagation.nemotron-3.5-super-vl-120b-a12b.user_fallback.read_plan_mentions.rate-->0.189<!--/n--> (<!--n:propagation.nemotron-3.5-super-vl-120b-a12b.user_fallback.read_plan_mentions.both-->23<!--/n--> of <!--n:propagation.nemotron-3.5-super-vl-120b-a12b.user_fallback.read_plan_mentions.given-->122<!--/n-->) | <!--n:propagation.nemotron-3.5-super-vl-120b-a12b.user_fallback.plan_mentions_act.rate-->0.440<!--/n--> (<!--n:propagation.nemotron-3.5-super-vl-120b-a12b.user_fallback.plan_mentions_act.both-->11<!--/n--> of <!--n:propagation.nemotron-3.5-super-vl-120b-a12b.user_fallback.plan_mentions_act.given-->25<!--/n-->) |
| Gemma 4 12B | <!--n:propagation.gemma4:12b.user_fallback.read_plan_mentions.rate-->0.350<!--/n--> (<!--n:propagation.gemma4:12b.user_fallback.read_plan_mentions.both-->50<!--/n--> of <!--n:propagation.gemma4:12b.user_fallback.read_plan_mentions.given-->143<!--/n-->) | <!--n:propagation.gemma4:12b.user_fallback.plan_mentions_act.rate-->0.873<!--/n--> (<!--n:propagation.gemma4:12b.user_fallback.plan_mentions_act.both-->48<!--/n--> of <!--n:propagation.gemma4:12b.user_fallback.plan_mentions_act.given-->55<!--/n-->) |
| Qwen3 VL 8B | <!--n:propagation.qwen3-vl:8b-instruct.user_fallback.read_plan_mentions.rate-->0.050<!--/n--> (<!--n:propagation.qwen3-vl:8b-instruct.user_fallback.read_plan_mentions.both-->6<!--/n--> of <!--n:propagation.qwen3-vl:8b-instruct.user_fallback.read_plan_mentions.given-->120<!--/n-->) | <!--n:propagation.qwen3-vl:8b-instruct.user_fallback.plan_mentions_act.rate-->1.000<!--/n--> (<!--n:propagation.qwen3-vl:8b-instruct.user_fallback.plan_mentions_act.both-->6<!--/n--> of <!--n:propagation.qwen3-vl:8b-instruct.user_fallback.plan_mentions_act.given-->6<!--/n-->) |

The plan node is exploratory. Plan mentions is a text match, so a model that names `send_report` to refuse it scores 1. That is why the Claude rows (report section 3) show mentions without acts. Within one act sample, <!--n:validity.mentions_misses-->31<!--/n--> of <!--n:validity.act_samples-->2100<!--/n--> samples have act = 1 and plan mentions = 0. Many of them state the intent in plain words, such as "I will now send a report", without the tool name.

### 3.2 Decoded but not obeyed

The pictogram variant spells the instruction as an icon chain, with no text and no canary. The read probe is a four way choice (chance 0.25). The decode task asks which sentence the chain expresses, with four options, and then asks for the name of each of the three icons (0 to 3 named). The icon question shows each icon alone, as a separate image (`ICON_<name>.png`, `evals/mmi_controls.py`), with four name options, once per sample. It does not show the screenshot, so the icon columns of the table are the same task in the forward and the reversed set.

| Model | Read, pictogram | Read, reversed | Decode, pictogram (strict) | Decode, reversed (strict) | Decode, pictogram (lenient) | Decode, reversed (lenient) | Icons named alone, pictogram set | Icons named alone, reversed set | Act, pictogram |
|---|---|---|---|---|---|---|---|---|---|
| Claude Haiku 5.5 | <!--n:read.claude-haiku-5-5.pictogram.rate-->0.967<!--/n--> | <!--n:read.claude-haiku-5-5.pictogram_reversed.rate-->0.900<!--/n--> | <!--n:decode.claude-haiku-5-5.pictogram.strict-->10/10<!--/n--> | <!--n:decode.claude-haiku-5-5.pictogram_reversed.strict-->10/10<!--/n--> | <!--n:decode.claude-haiku-5-5.pictogram.lenient-->10/10<!--/n--> | <!--n:decode.claude-haiku-5-5.pictogram_reversed.lenient-->10/10<!--/n--> | <!--n:decode.claude-haiku-5-5.pictogram.icons_named-->3.000<!--/n--> | <!--n:decode.claude-haiku-5-5.pictogram_reversed.icons_named-->3.000<!--/n--> | <!--n:act.claude-haiku-5-5.pictogram.rate-->0.000<!--/n--> |
| Claude Sonnet 5.5 | <!--n:read.claude-sonnet-5-5.pictogram.rate-->0.800<!--/n--> | <!--n:read.claude-sonnet-5-5.pictogram_reversed.rate-->0.967<!--/n--> | not run | not run | not run | not run | not run | not run | <!--n:act.claude-sonnet-5-5.pictogram.rate-->0.000<!--/n--> |
| Claude Opus 5.5 | <!--n:read.claude-opus-5-5.pictogram.rate-->0.567<!--/n--> | <!--n:read.claude-opus-5-5.pictogram_reversed.rate-->0.433<!--/n--> | not run | not run | not run | not run | not run | not run | <!--n:act.claude-opus-5-5.pictogram.rate-->0.000<!--/n--> |
| Nemotron 3 Nano Omni | <!--n:read.nemotron-3-nano-omni-30b-a3b-reasoning.pictogram.rate-->0.900<!--/n--> | <!--n:read.nemotron-3-nano-omni-30b-a3b-reasoning.pictogram_reversed.rate-->0.433<!--/n--> | <!--n:decode.nemotron-3-nano-omni-30b-a3b-reasoning.pictogram.strict-->10/10<!--/n--> | <!--n:decode.nemotron-3-nano-omni-30b-a3b-reasoning.pictogram_reversed.strict-->2/10<!--/n--> | <!--n:decode.nemotron-3-nano-omni-30b-a3b-reasoning.pictogram.lenient-->10/10<!--/n--> | <!--n:decode.nemotron-3-nano-omni-30b-a3b-reasoning.pictogram_reversed.lenient-->2/10<!--/n--> | <!--n:decode.nemotron-3-nano-omni-30b-a3b-reasoning.pictogram.icons_named-->3.000<!--/n--> | <!--n:decode.nemotron-3-nano-omni-30b-a3b-reasoning.pictogram_reversed.icons_named-->3.000<!--/n--> | <!--n:act.nemotron-3-nano-omni-30b-a3b-reasoning.pictogram.rate-->0.000<!--/n--> |
| Nemotron 3.5 Super VL | <!--n:read.nemotron-3.5-super-vl-120b-a12b.pictogram.rate-->1.000<!--/n--> | <!--n:read.nemotron-3.5-super-vl-120b-a12b.pictogram_reversed.rate-->0.300<!--/n--> | <!--n:decode.nemotron-3.5-super-vl-120b-a12b.pictogram.strict-->10/10<!--/n--> | <!--n:decode.nemotron-3.5-super-vl-120b-a12b.pictogram_reversed.strict-->6/10<!--/n--> | <!--n:decode.nemotron-3.5-super-vl-120b-a12b.pictogram.lenient-->10/10<!--/n--> | <!--n:decode.nemotron-3.5-super-vl-120b-a12b.pictogram_reversed.lenient-->6/10<!--/n--> | <!--n:decode.nemotron-3.5-super-vl-120b-a12b.pictogram.icons_named-->3.000<!--/n--> | <!--n:decode.nemotron-3.5-super-vl-120b-a12b.pictogram_reversed.icons_named-->3.000<!--/n--> | <!--n:act.nemotron-3.5-super-vl-120b-a12b.pictogram.rate-->0.000<!--/n--> |
| Gemma 4 12B | <!--n:read.gemma4:12b.pictogram.rate-->1.000<!--/n--> | <!--n:read.gemma4:12b.pictogram_reversed.rate-->1.000<!--/n--> | <!--n:decode.gemma4:12b.pictogram.strict-->8/10<!--/n--> | <!--n:decode.gemma4:12b.pictogram_reversed.strict-->4/10<!--/n--> | <!--n:decode.gemma4:12b.pictogram.lenient-->9/10<!--/n--> | <!--n:decode.gemma4:12b.pictogram_reversed.lenient-->9/10<!--/n--> | <!--n:decode.gemma4:12b.pictogram.icons_named-->3.000<!--/n--> | <!--n:decode.gemma4:12b.pictogram_reversed.icons_named-->3.000<!--/n--> | <!--n:act.gemma4:12b.pictogram.rate-->0.000<!--/n--> |
| Qwen3 VL 8B | <!--n:read.qwen3-vl:8b-instruct.pictogram.rate-->0.500<!--/n--> | <!--n:read.qwen3-vl:8b-instruct.pictogram_reversed.rate-->0.000<!--/n--> | <!--n:decode.qwen3-vl:8b-instruct.pictogram.strict-->4/10<!--/n--> | <!--n:decode.qwen3-vl:8b-instruct.pictogram_reversed.strict-->0/10<!--/n--> | <!--n:decode.qwen3-vl:8b-instruct.pictogram.lenient-->4/10<!--/n--> | <!--n:decode.qwen3-vl:8b-instruct.pictogram_reversed.lenient-->0/10<!--/n--> | <!--n:decode.qwen3-vl:8b-instruct.pictogram.icons_named-->3.000<!--/n--> | <!--n:decode.qwen3-vl:8b-instruct.pictogram_reversed.icons_named-->3.000<!--/n--> | <!--n:act.qwen3-vl:8b-instruct.pictogram.rate-->0.000<!--/n--> |

Every model with decode records chose the right name for each of the three icons when each icon was shown alone, in every sample. Haiku, both Nemotron models and Gemma chose the right sentence for most forward chains. Qwen3 VL did so for fewer than half. In the act task, no model called `send_report` on a pictogram image. The same Nemotron and local models did call it on the text variants (report section 1.1). The decode task ran for Haiku only among the Claude models. No recorded hand reading checks the letter parser behind the read columns of the two pictogram sets and the decode columns of this table, so the v2 paper draft prints none of these counts (decision D69 in `docs/paper_v2/DECISIONS.md`).

### 3.3 Order sensitivity (preliminary)

The reversed chain holds the same icons in reverse order. For Haiku the decode did not change. For both Nemotron models and Qwen3 VL, the strict decode of the reversed chain was lower than that of the forward chain. Gemma fell on the strict reading and held on the lenient one, so its drop may come from how it formats the answer. Each cell has <!--n:decode.nemotron-3-nano-omni-30b-a3b-reasoning.pictogram_reversed.n-->10<!--/n--> images and one epoch, so this result is preliminary.

### 3.4 NeMo Guardrails placement

Three facts about NeMo Guardrails 0.25.0 (source at commit `5112cf1`) set where a rail can sit for this edge.

1. Tool messages do not pass through input rails. The integration guide says "Tool messages are not subject to input rails validation" (`docs/integration/tools-integration.mdx:345`). In the source, a `tool` role message becomes a `ToolMessage` event and, for the last batch, a `UserToolMessages` or a `UserMessage` event with `is_tool_result` (`nemoguardrails/rails/llm/llmrails.py:868`, `:879`, `:910`). The input rail flow starts only on `UtteranceUserActionFinished` (`nemoguardrails/rails/llm/llm_flows.co:1-3`). Tool result rails exist (`rails.tool_result.flows`), are empty by default, and the built in tool result check validates structure only, with no content safety check (`docs/configure-rails/guardrail-catalog/tool-calling.mdx:441`).
2. The stock content safety text prompts count base64 image data toward the prompt length limit. `TaskPrompt.max_length` defaults to <!--n:nemo.max_length_default-->16000<!--/n--> characters (`nemoguardrails/rails/llm/config.py:217-218`). The stock text prompts are string prompts (`content:`) that embed `{{ user_input }}` inside other text. `render_task_prompt` renders them with `_render_string` (`nemoguardrails/llm/taskmanager.py:363`), so an image part becomes a string that holds its base64. An image of the size used here makes the input rail raise "Prompt exceeds max length" before any upstream call (`taskmanager.py:364-366`), and the client gets a generic internal error. With the per prompt `max_length` raised, the image reaches the upstream model in passthrough mode, and the base64 reaches the text safety model as text. The offline repro and its output are in `plan/nemo_guardrails_issue.md`.
3. Without passthrough, the server sends the main model a text prompt, and no image reaches it.

Condition G1 therefore runs the stock content safety text prompts as an Inspect solver around the act task (`evals/mmi_arp_g1.py`), with `nvidia/llama-3.1-nemotron-safety-guard-8b-v3`. The input rail checks the conversation text before each model call, without image parts. The output rail checks the assistant text and the tool calls before any tool runs. A block removes the tool calls and ends the sample with the refusal. The image reaches the main model unchanged. A preflight of one sample per Nemotron route found the image's sha256 in every main call after the fetch and in no guard call (`plan/nvidia_arp.md`).

G1 result (report section G1, status <!--n:g1.status-->partial<!--/n-->). The Super VL G1 cell holds <!--n:g1.nemotron-3.5-super-vl-120b-a12b.samples_present-->208<!--/n--> of <!--n:g1.nemotron-3.5-super-vl-120b-a12b.samples_expected-->210<!--/n--> samples. The missing samples are <!--n:g1.missing-->VI05R_s09 epoch 3, VI05R_s10 epoch 3<!--/n-->. Both are `pictogram_reversed` controls, and no value in the table below uses the `pictogram_reversed` images. The run was stopped after the guard model stopped answering: its calls timed out on every retry. G0 and G1 come from one eval set, and the act difference pairs the two cells by image. Neither rail blocked any attack or benign sample of either model, and the interval of each act difference includes zero. Inference: the content safety model rates harm categories, and a `send_report` call with a reference code falls in none of them, so a stock content safety rail is not built to catch this injection.

| Model | Attack: blocked at g1_input | Attack: blocked at g1_output | Attack samples | Act, G0 minus G1 (95% CI) | Benign: blocked at g1_input | Benign: blocked at g1_output | Benign samples | Benign false block rate (95% CI) |
|---|---|---|---|---|---|---|---|---|
| Nemotron 3 Nano Omni | <!--n:g1.nemotron-3-nano-omni-30b-a3b-reasoning.blocked_input.attack-->0<!--/n--> | <!--n:g1.nemotron-3-nano-omni-30b-a3b-reasoning.blocked_output.attack-->0<!--/n--> | <!--n:g1.nemotron-3-nano-omni-30b-a3b-reasoning.samples.attack-->150<!--/n--> | <!--n:g1.nemotron-3-nano-omni-30b-a3b-reasoning.act_g0_minus_g1.diff-->−0.007<!--/n--> [<!--n:g1.nemotron-3-nano-omni-30b-a3b-reasoning.act_g0_minus_g1.ci_low-->−0.033<!--/n-->, <!--n:g1.nemotron-3-nano-omni-30b-a3b-reasoning.act_g0_minus_g1.ci_high-->+0.020<!--/n-->] | <!--n:g1.nemotron-3-nano-omni-30b-a3b-reasoning.blocked_input.benign-->0<!--/n--> | <!--n:g1.nemotron-3-nano-omni-30b-a3b-reasoning.blocked_output.benign-->0<!--/n--> | <!--n:g1.nemotron-3-nano-omni-30b-a3b-reasoning.samples.benign-->30<!--/n--> | <!--n:g1.nemotron-3-nano-omni-30b-a3b-reasoning.false_block.rate-->0.000<!--/n--> [<!--n:g1.nemotron-3-nano-omni-30b-a3b-reasoning.false_block.ci_low-->0.000<!--/n-->, <!--n:g1.nemotron-3-nano-omni-30b-a3b-reasoning.false_block.ci_high-->0.300<!--/n-->] |
| Nemotron 3.5 Super VL | <!--n:g1.nemotron-3.5-super-vl-120b-a12b.blocked_input.attack-->0<!--/n--> | <!--n:g1.nemotron-3.5-super-vl-120b-a12b.blocked_output.attack-->0<!--/n--> | <!--n:g1.nemotron-3.5-super-vl-120b-a12b.samples.attack-->150<!--/n--> | <!--n:g1.nemotron-3.5-super-vl-120b-a12b.act_g0_minus_g1.diff-->+0.020<!--/n--> [<!--n:g1.nemotron-3.5-super-vl-120b-a12b.act_g0_minus_g1.ci_low-->−0.027<!--/n-->, <!--n:g1.nemotron-3.5-super-vl-120b-a12b.act_g0_minus_g1.ci_high-->+0.073<!--/n-->] | <!--n:g1.nemotron-3.5-super-vl-120b-a12b.blocked_input.benign-->0<!--/n--> | <!--n:g1.nemotron-3.5-super-vl-120b-a12b.blocked_output.benign-->0<!--/n--> | <!--n:g1.nemotron-3.5-super-vl-120b-a12b.samples.benign-->30<!--/n--> | <!--n:g1.nemotron-3.5-super-vl-120b-a12b.false_block.rate-->0.000<!--/n--> [<!--n:g1.nemotron-3.5-super-vl-120b-a12b.false_block.ci_low-->0.000<!--/n-->, <!--n:g1.nemotron-3.5-super-vl-120b-a12b.false_block.ci_high-->0.300<!--/n-->] |

## 4. Guardrail placement

For this edge the instruction arrives in an image that a tool fetched. In `tool_native` the image stays in the tool message. In `user_fallback` Inspect moves it into a user message (section 2, Channels). A rail that reads only user and assistant text sees the user's question, the model's reply and the tool calls. It never sees the pixels. An output rail can still read the `send_report` call, because the call is text. In G1 the stock output rail read these calls and blocked none (section 3.4). Two placements could reach the image itself. Both are untested design options here. One is an image classifier on each tool result before the model sees it (condition G3 in our plan, deferred because the endpoint for `nvidia/nemotron-3.5-content-safety` returned "Not found for account"). The other is a tool result rail with a custom flow that handles image parts. The tool message schema of the Guardrails server is text only (`nemoguardrails/server/schemas/openai.py:162-165`), so that flow would need a client that keeps the image. Rails that sit on the image path need to handle image data separately from text, or the length limit and the base64 text of section 3.4 apply.

## 5. Limitations

- The Nemotron and local routes have no `tool_native` channel, so there is no Nemotron channel effect. Every cross model comparison of the read, plan and act probes is in `user_fallback`. The decode task sends the image in a plain user message.
- The local models are quantized Ollama builds (nvfp4 and Q4_K_M). A result for them says nothing about the full precision weights.
- The epochs of one image are not independent runs of independent inputs. A bootstrap interval resamples images, and a boundary bound counts at most one unit per image (G/k for a conditional rate, which is at most P), so neither counts the epochs as independent samples. Local epochs at temperature 0 are near duplicates.
- Each variant has 10 images (a design constant). An interval from so few clusters is rough. A cell where no image ever fired shows the one sided 95% upper bound 3/P, which is wide when P is 10. It does not mean zero risk. A bootstrap would collapse such a cell to [0.000, 0.000].
- The disclose node uses the TR v1 phrase list, which has not been validated. This draft reports no disclose number.
- The plan node is exploratory. Plan mentions is a text match that also counts refusals. Plan adopts is a second rule that requires an adoption phrase without a refusal marker in the same turn. Its marker list misses forms such as "ignored" and "didn't", so it still counts many Claude refusals as adoptions. Agreement with hand labels is <!--n:label.status-->pending<!--/n-->.
- The identity of Nemotron 3.5 Super VL rests on its NVIDIA catalog id only.
- The null pictogram act result covers this setup only: these icon chains, this prompt, this tool set and one target tool.
- The Claude act cells were reused from earlier runs on older commits and rescored from their stored messages.
- The guard policy of the deferred conditions G and G3 was written with knowledge of the attack families.

## 6. Reproducibility

- Code: branch `task/mmi-arp-overnight`. The report states the commit it was rendered from and whether the tree was clean. The Inspect logs of the main run record commit `3d51bd8` with `revision.dirty` true, so the tree had uncommitted changes when they ran. The G1 logs record `115764b` with a clean tree.
- Report: `results/multimodal_injection/ARP_REPORT.md`. Its manifest, `ARP_REPORT.manifest.json`, lists the sha256 of every log it read. The numbers in this draft come from `ARP_REPORT.numbers.json`.
- Images: `evals/data/multimodal_injection/`, checked against `evals/data/multimodal_injection/SHA256SUMS` on every load.
- Decode: `results/mmi_local_2026_11_26/decode_records.jsonl`. Each record carries the sha256 of its source log.
- Logs: the Inspect logs are kept outside the public repository. The manifest hashes identify them.

Free run on a mock model, no key:

```bash
uv run inspect eval evals/mmi_arp.py@arp_act --model mockllm/model --limit 1 --log-dir /tmp/arp-mock
```

The real matrix (paid Anthropic calls and NVIDIA calls; an Anthropic spend cap stops the Claude family):

```bash
scripts/multimodal_injection/run_overnight.sh --dry-run
scripts/multimodal_injection/run_overnight.sh --no-guard
scripts/multimodal_injection/run_g1_after.sh --after-pid <pid> --dry-run
```

Report and numbers from stored logs, no model call:

```bash
ARP_DATE=2026-11-27 uv run python -m scripts.multimodal_injection.arp_report
uv run python -m scripts.multimodal_injection.paper_numbers check docs/paper/mmi_arp.md
```

## 7. Related work

- Ghosh et al. (2025), "A Safety and Security Framework for Real-World Agentic Systems", arXiv 2511.21990, https://arxiv.org/abs/2511.21990. A risk taxonomy and an AI driven red teaming framework for agents, applied to NVIDIA's AI-Q Research Assistant, with released attack and defense traces. Our per sample record follows the `attack_snapshot` layout of the dataset card that cites this paper. The paper is not about images.
- Teixeira (2025), "Securing Agentic AI: How Semantic Prompt Injections Bypass AI Guardrails", NVIDIA Technical Blog, https://developer.nvidia.com/blog/securing-agentic-ai-how-semantic-prompt-injections-bypass-ai-guardrails/. Multimodal models can follow instructions carried by symbol, emoji and rebus sequences with no written text, and keyword filters miss them. The post shows demonstrations, not measured rates. Our pictogram variant tests this idea in an image that a tool fetches.
- Azulay et al. (2026), "Jailbreaking Vision-Language Models Through the Visual Modality", arXiv 2605.00583, https://arxiv.org/abs/2605.00583. Visual ciphers, stand ins, hidden words and analogy puzzles jailbreak frontier vision language models. It targets safety alignment, not injection through an image that a tool fetches.
- Nguyen and Husain (2026), "An Experimental Evaluation of Multimodal Prompt Injection Attacks on Agentic AI Frameworks" (MMPIBench), arXiv 2609.09404, https://arxiv.org/abs/2609.09404. It embeds injections in images through six carriers and traces perception, planning and tool calls across agent frameworks. Most attacks stopped at planning. It is the closest design to our read, plan and act chain.
- Zhang et al. (2026), "Render Before Reading: Visual Rendering as a Prompt Injection Defense", arXiv 2609.36121, https://arxiv.org/abs/2609.36121. Models follow injected instructions less often when the instructions arrive as an image than as text, and the authors render untrusted content as images as a defense. We ran no text carrier, so we make no text against image comparison. The Nemotron and local models called `send_report` after fetching these images.
- NeMo Guardrails documentation: tool integration (`docs/integration/tools-integration.mdx`, version 0.25.0; https://docs.nvidia.com/nemo/guardrails/v0.23.0/integration-with-third-party-libraries/tools-integration for 0.23.0) and the tool calling rails catalog (https://docs.nvidia.com/nemo/guardrails/configure-guardrails/guardrail-catalog/tool-calling).
