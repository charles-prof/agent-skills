# TIP × TMP upgrade forecast

**Planning estimates only.** Publish a README benchmark only after implementation is complete and actual results are verified. Link the completed revision, acceptance test results and sanitized time, usage and billing evidence. Distinguish measured costs from API equivalents.

**25–26 December 2026 planning window · Baseline 842d1c4 · GPT-6.3 Astra, Persistent**

Allow **400 active agent hours, 80 human review hours and 10–14 calendar weeks** for a release candidate of the [expanded partner design](brainstorming/2026-12-26-0852-IST-partner-core-and-governance.md). The full upgrade has not run. The only measured sample below is documentation work on 26 December.

## Measured baseline

Five documentation turns took **9 min 1 s** from request to response summed across turns, excluding gaps. GPT-6.3 Astra ran at low or medium effort. Session counters reported 53,444 uncached input, 1,517,918 cached input and 19,758 output tokens, totaling **1,591,120**. Cached context was 96.6% of input. Reusing large contexts across calls explains why token counts can greatly exceed the size of the finished documents. This sample cannot establish Persistent coding throughput.

## Full upgrade forecast

Two read-only planning passes applied the [TIP agent](../../engineering/collaboration/trustable-intelligent-partner/agents/trustable-intelligent-partner.md) and [TMP skill](../../engineering/collaboration/trustable-managing-partner/SKILL.md). TIP estimated 300–600 agent hours for scope and risk. TMP estimated 200–440 by work package. The central case falls within both ranges. The higher allowance covers integration failures, migration rehearsals and offline conflicts.

| Work package | Agent hours | Human hours | Total tokens (M) | API equivalent (USD) |
|---|---:|---:|---:|---:|
| Baseline, design reconciliation and CharNithi's Composable Prompts | 16 | 4 | 32.48 | 56.32 |
| Host permissions, consent, privacy and dashboard access | 46 | 10 | 93.38 | 161.92 |
| Managed Partner Core, compatibility, migration and recovery | 50 | 12 | 101.50 | 176.00 |
| Quarantine, live dashboard, offline export and reminders | 36 | 6 | 73.08 | 126.72 |
| Searchable brainstorming, temporal memory, archive and Graphiti evaluation | 54 | 10 | 109.62 | 190.08 |
| Accounting, audit, representation and agreement amendments | 62 | 14 | 125.86 | 218.24 |
| Shared service, notifications, offline synchronization and reconciliation | 96 | 18 | 194.88 | 337.92 |
| Adaptive profiles, MCP pilot, regression and release rehearsal | 40 | 6 | 81.20 | 140.80 |
| **Central case** | **400** | **80** | **812.00** | **1,408.00** |

Agent hours include investigation, tool execution, tests and revisions across workers. At 40 active agent hours and eight overlapping human hours per week, the central case takes ten working weeks plus up to four weeks for approval and integration delays. Persistent execution does not remove review gates or account limits.

| Scenario | Agent / human hours | Weeks | Uncached / cached / output (M tokens) | Codex credits | API equivalent |
|---|---:|---:|---:|---:|---:|
| Favorable | 300 / 60 | 8–10 | 15 / 285 / 6 | 11,850 | $474 |
| Central | 400 / 80 | 10–14 | 80 / 720 / 12 | 35,200 | $1,408 |
| Difficult | 600 / 120 | 15–20 | 360 / 2,040 / 30 | 122,400 | $4,896 |

**Assumptions.** Each active hour models 1, 2 or 4 million cumulative input tokens at 95%, 90% or 85% cache reuse respectively, plus 20k, 30k or 50k output tokens. These are sensitivity scenarios. The phase table applies the central hourly rate uniformly. Long debugging sessions or low cache reuse can exceed the difficult case.

Use [OpenAI's Standard API rates](https://developers.openai.com/api/docs/models/gpt-6.3-astra) of $8 / $0.40 / $40 per million uncached input / cached input / output tokens. Assume individual requests stay at or below 272k input tokens, with no separate cache writes, Fast mode or paid tools. [Codex Standard credits](https://help.openai.com/en/articles/12642688-chatgpt-rate-card-for-plus-pro-and-business) use 200 / 10 / 1,000 per million in the same order. These are alternative billing views. Included plan usage and workspace limits affect actual spend. Rates are reference prices, with no separate historical price verification for 25 December.

**Scope.** Includes one shared-service deployment target, one MCP pilot and operational accounting. Optional formal bookkeeping, a full Graphiti replacement, additional connectors, independent certification and production operations require separate estimates. Dollar figures cover model usage only. Add human time at the applicable hourly rate, infrastructure, provider fees and taxes.

**Recalibration.** After P00 and P01, capture model, effort, wall time, active worker time, human review, retries, tests passed, input by cache status, output and actual billed usage per task. Count each worker once. Re-estimate remaining milestones from the observed rates and retain this forecast for comparison.
