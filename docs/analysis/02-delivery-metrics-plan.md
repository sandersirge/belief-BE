# Analysis 2: Delivery Metrics Plan

We have no production environment yet (see `.gitlab-ci.yml`: `deploy` and
`smoke-tests` are TODO placeholder jobs). All four DORA metrics are defined
around "a change reached production," so for phase 1 we pick the closest
observable proxy in GitLab for each metric and are explicit about how it
differs from the real thing.

| Metric                  | Proxy event in phase 1                                            | Where the data comes from                                                                                                                     | How the proxy differs from the real metric                                                                                                                                            | Phase 2 definition |
|-------------------------|-------------------------------------------------------------------|-----------------------------------------------------------------------------------------------------------------------------------------------|---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|--------------------|
| Deployment frequency    | Merge commit landing on `main`                                    | GitLab Merge Requests API, filtered by `target_branch=main` and `state=merged` (or the MR list UI filtered the same way)                      | Overcounts: a merge to `main` is not an actual release to users — nothing is deployed anywhere yet, so every merge inflates the count relative to real deploys.                       | *(leave blank)*    |
| Lead time for changes   | Time from a merge request's first commit to its merge into `main` | GitLab MR API: `created_at`/`merged_at` on the MR, or the first commit's timestamp via the Commits API for a truer "first commit" start point | Understates: it stops at merge and never reaches an actual production release, so it misses the entire deploy-and-verify segment of real lead time (build image, deploy, smoke-test). | *(leave blank)*    |
| Change failure rate     | Not measurable in phase 1                                         | —                                                                                                                                             | No production exists yet, so there is no way to observe a change causing a production incident.                                                                                       | *(leave blank)*    |
| Time to restore service | Not measurable in phase 1                                         | —                                                                                                                                             | No deployed/monitored service exists yet to go down or be restored.                                                                                                                   | *(leave blank)*    |

## What would have to exist for the "not measurable" rows to become measurable

- **Change failure rate**: a deployed environment, plus a way to link a
  specific deployed change to an observed incident — e.g. a rollback
  deployment, a triggered alert, or an incident/bug explicitly tied back to
  a release (a label on the MR/issue that caused it, or a GitLab
  `environment`/deployment record marked as failed).
- **Time to restore service**: a deployed, monitored service, plus incident
  timestamps — when it went down (alert fired / health check failed) and
  when it was confirmed back up (health check passing again, or the
  incident manually closed).

## Traps deliberately avoided

- **Lead time is not pipeline duration.** Pipeline duration is only the CI
  run segment; our proxy measures the full commit-to-merge span (including
  time in review, waiting on approvals, etc.), which is closer to real lead
  time even though it still stops short of an actual deploy.
- **A red pipeline on a feature branch is not counted as a change
  failure.** That's the quality gate (lint/type-check/test stages) doing
  its job before a change ever reaches `main` — counting it would penalize
  exactly the behavior we want. Only a failure discovered *after* a change
  has merged/deployed would count once we have a real change failure rate
  to compute in phase 2.
