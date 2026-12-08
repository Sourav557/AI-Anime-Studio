# OpenRouter Provider Test

Date: 2026-12-08

## Configuration added

```text
provider id:   openrouter
base URL:      https://openrouter.ai/api/v1
default model: openrouter/auto
key sources:   OPENROUTER_API_KEY
               ~/.openrouter/api_key
               Settings -> Provider keys -> OpenRouter API key
headers:       HTTP-Referer: https://animeaistudio.local
               X-Title: Anime AI Studio
```

Settings and New Project provider lists now include **OpenRouter**. The API base
URL is filled automatically when OpenRouter is selected.

## What was verified

```text
public models endpoint:  reachable
models returned:         471
openrouter/auto:         present
openai/gpt-4o-mini:      present
anthropic/claude-sonnet-4.5: present
google/gemini-2.5-flash-lite: present
provider resolution:     base URL and model correct
missing key:             clear OPENROUTER_API_KEY error
dummy key request:       HTTP 401 AuthenticationError, as expected
real generation:         not run; no valid key in this environment
```

## Real test blocked

No `OPENROUTER_API_KEY` and no `~/.openrouter/api_key` exist here. A key can
now also be entered in Settings -> Provider keys; the agent passes it directly
to the provider without requiring an environment variable. An OmniRoute
key file exists, but it is not an OpenRouter credential and was not reused.

To run the real 20-request A/B:

```powershell
$env:OPENROUTER_API_KEY="<your key>"
python tools/agent_learning_benchmark.py
```

For a real-provider benchmark, the script must be pointed at OpenRouter instead
of the deterministic preference planner. That is the next step once a key is
available.

## Honest conclusion

```text
OpenRouter integration: wired and configuration-tested
OpenRouter model quality: untested without a key
Agent learning loop: tested with deterministic providers
```

No claim of real-provider editorial quality should be made until that keyed
A/B is run.
