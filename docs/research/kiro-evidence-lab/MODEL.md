# Which Kiro model should I use?

**Start with Claude Sonnet 5.5, Effort `high`, Thinking `adaptive`.** Use the same settings for the whole exercise. The prompts combine code review, tests and evidence checks. Kiro lists this model for scoped coding and review, and explicitly documents this effort level. My fallback is **Claude Opus 5 with `high` effort and `adaptive` thinking** if Sonnet 5.5 is unavailable and your organization approves it.

Kiro lists relative credit multipliers of 1.3x and 2.2x respectively. Actual credits depend on the work performed. These are documented options and an engineering recommendation. **Live Kiro NOT RUN.** No model comparison or credit measurement supports a performance claim. A zero live budget means keep the exercise offline.

## Set and verify the model before sending the prompt

**IDE.** Open a local chat. Click the model button in the input bar, select **Claude Sonnet 5.5**, choose **Thinking** if offered, then move the **Effort** slider to **high**. Hover over the model button to confirm both model and effort. The button itself shows only the model. Cloud sessions and new Agent Focus Mode drafts can hide the effort controls.

**CLI V3.** For an approved signed-in executable and a separately authorized session, list the models first. Set `MODEL_ID` to the exact identifier returned for the chosen model. Availability varies by plan, region and policy.

```sh
"$KIRO_BIN" chat --list-models --format json
# Set MODEL_ID from the listing before continuing.
"$KIRO_BIN" chat --v3 --model "${MODEL_ID:?Set MODEL_ID from the listing}" --effort high
```

Open `/model` to inspect the selected model and Thinking setting. Open `/effort` to confirm **high**. The launch flags are session-local. Avoid saving defaults or changing the fallback setting. A new chat or agent switch can change the selection.

**Web.** Choose the model in the composer and set the adjacent reasoning effort selector before sending. Recheck each new session.

The documented Claude effort names for both recommended models are `low`, `medium`, `high`, `xhigh` and `max` with adaptive thinking. Use only settings the client offers. If neither combination is available, record the missing prerequisite. For comparisons, record the actual model named in any fallback notice and retain the affected attempt separately. Auto routing can vary by request.

## Official sources

Retrieved 2026-12-13. Dates below are [sitemap](https://kiro.dev/sitemap.xml) modification dates.

- [Models](https://kiro.dev/docs/models/) and [Available models](https://kiro.dev/docs/models/available-models/), 2026-12-10. Availability, multipliers and fallback behavior.
- [Reasoning effort](https://kiro.dev/docs/models/effort/), 2026-11-11. Supported values, controls and persistence.
- [CLI commands](https://kiro.dev/docs/reference/cli-commands/) and [Slash commands](https://kiro.dev/docs/reference/slash-commands/), 2026-12-10. Launch flags and in-session verification.
