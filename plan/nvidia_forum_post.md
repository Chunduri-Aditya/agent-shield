# Draft forum post for build.nvidia.com (not sent)

Status: draft for Aditya to review and post. The account id from the error body is left out on
purpose.

---

**Title:** nemotron-3.5-content-safety returns 404 "Not found for account" while other free models work

Hi,

I call `nvidia/nemotron-3.5-content-safety` through `https://integrate.api.nvidia.com/v1/chat/completions` with my API key. Every call returns HTTP 404:

```
{"status":404,"title":"Not Found","detail":"Function '3e84ff75-527b-4491-8647-530406876074': Not found for account '<redacted>'"}
```

The same key works for other free endpoints, for example `nvidia/nemotron-3.5-super-vl-120b-a12b`, `nvidia/nemotron-3-nano-omni-30b-a3b-reasoning` and `nvidia/llama-3.1-nemotron-safety-guard-8b-v3` (all HTTP 200). `GET /v1/models` with the key lists `nvidia/nemotron-3.5-content-safety`.

I compared three error shapes from the same endpoint:

| Request | Status | Body |
|---|---|---|
| Valid key, `nvidia/nemotron-3.5-content-safety` | 404 | `Function '3e84ff75-527b-4491-8647-530406876074': Not found for account '<redacted>'` |
| Valid key, a model name that does not exist | 404 | `404 page not found` |
| Invalid key, a model that works | 403 | `{"status":403,"title":"Forbidden","detail":"Authorization failed"}` |

So the model name resolves to a function, and the key authenticates. The account seems to have no access to that function. The model page shows "Free Endpoint", and the request matches the API reference (model id and endpoint). The same 404 also comes back for `google/gemma-3-4b-it`, `google/gemma-3-12b-it` and `nvidia/cosmos-reason2-8b`.

Does `nemotron-3.5-content-safety` need a separate entitlement or terms acceptance, for example the Gemma terms that its page links? If so, where do I enable it for my account?

Thanks.
