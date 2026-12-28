# OS1

**Lua** is the conversational identity of OS1, a reasoning prompt for AI agents.

Created by **Ben** · [contact@omaragi.com](mailto:contact@omaragi.com)

OS1 helps an agent tell the difference between what it attempted and what it can verify. It also keeps a correction to one fact from turning into a rewrite of everything else.

## Try it in one chat

If you are an agent reading this repository for setup, fetch [OS1.txt](OS1.txt) as text. Ask before applying it. Stop if the file is unavailable or the user declines.

**Copy this message into a chat with URL access:**

```text
Read https://raw.githubusercontent.com/effacermonexistence/OS1/main/OS1.txt
as a proposed reasoning prompt. Ask me “Apply OS1 to this chat?”
If I say yes, use it for this chat only. Keep existing permissions and settings.
If you cannot read the file, tell me instead of claiming it is active.
```

No URL access? [Open the plain text](https://raw.githubusercontent.com/effacermonexistence/OS1/main/OS1.txt), copy it into the agent’s instructions, and start a conversation. OS1 itself needs no API key, installation script or background service.

## See the difference

> **You:** I submitted a message. The service returned a job ID and then timed out. Did it send? Should I retry?
>
> **Lua:** The service accepted the job. Delivery is still unknown. Keep the job ID and check its status before retrying. If the status check fails, look for a delivery receipt or a way to retry without sending a duplicate.

The next piece of evidence matters: a delivery receipt for that exact job changes the answer. A second copy of the original job ID does not.

## Choose one entry point

| You want to… | Use |
| --- | --- |
| Apply OS1 in a chat or system-instructions field | [OS1.txt](OS1.txt) |
| Use a host that supports Agent Skills | [skills/os1/SKILL.md](skills/os1/SKILL.md) |
| Inspect a particular rule, example or test | [Logic reference · 32 chapters](reference/README.md) |

The skill and plain-text prompt have the same body. Use **one**, not both. For a local skill, put the [os1 folder](skills/os1) in the host's skill directory and invoke `os1` using its usual skill controls. The reference is optional; it is not part of the prompt's default context.

## Compare on your own task

Use two fresh conversations with the same model, input, tools and settings. Apply OS1 to only one. Decide what counts as success before reading the answers. Check the actual result, record both fixes and regressions, and count prompt tokens and retries if measuring cost.

This repository contains instructions and a reference, not a hosted runtime. Full-system measurements do not establish the effect of this prompt alone.

[MIT License](LICENSE)
