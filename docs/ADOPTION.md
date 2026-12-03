# Adoption feedback and measurement

ReportX does not add product analytics, usage tracking, or telemetry. Adoption signals are collected only when a user chooses to submit feedback publicly through the [adoption feedback issue form](https://github.com/fawaz-komo/reportx/issues/new?template=adoption-feedback.yml). Do not include client names, target systems, vulnerability details, evidence, credentials, or other sensitive engagement information.

## What to learn from

Prioritize evidence that someone can complete a useful, authorized workflow:

- Voluntary reports of whether a user got through local setup and completed a workflow such as recording a finding, linking evidence, or exporting a report.
- Repeated setup blockers or workflow friction in those reports and ordinary issue discussions.
- Maintainer and contributor activity that leads to tested fixes or documentation improvements.

Repository stars, forks, page views, and clones can provide context through GitHub's repository Insights when available, but are not evidence of successful use and are not success guarantees. Do not infer unique active users from these aggregate counts.

## Lightweight review

Review new feedback and relevant issues at each release or at least quarterly. Summarize patterns, not people or engagement details, and turn actionable friction into focused issues. A maintainer can keep a short running record in release notes or project discussions using this format:

| Review period | Voluntary workflow reports | Completed workflow reports | Main setup/workflow friction | Follow-up issue(s) |
|---|---:|---:|---|---|
| YYYY-MM | — | — | — | — |

Count only feedback users deliberately submitted. Leave values unknown rather than estimating from telemetry that ReportX does not collect. Do not contact users or publish a release as part of this process without a separate decision.
