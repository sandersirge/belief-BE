# belief-be Helm chart

AI assistance: written by Ralf Andreas Vendel with Claude (Anthropic, Nov 2026), then reviewed and
tested by the developer. See [README.md](../../README.md#ai-usage).

Deploys the BELIEF backend and its PostgreSQL database. One chart serves both environments:
`values.yaml` holds the shared settings, and `values-staging.yaml` / `values-prod.yaml` hold only what
differs. Requires Helm 4.

| Object | Name |
| --- | --- |
| Backend Deployment, Service, ConfigMap | `belief-be`, `belief-be`, `belief-be-config` |
| Database Deployment, Service, ConfigMap | `belief-db`, `belief-db`, `belief-db-config` |

The names match the manifests in `k8s/`, so the frontend's Nginx (`belief-be:8000`) and the
`belief-secrets` Secret keep working.

**Not in the chart, created separately in each namespace:**

- `belief-secrets` (`POSTGRES_PASSWORD`, `DATABASE_URL`), written by the deploy job from protected
  GitLab CI/CD variables. Secret values never go into values files.
- `belief-gitlab-be` registry pull Secret, created by hand.
- The PersistentVolumeClaims in `k8s/storage/`, applied by hand, so `helm uninstall` can never
  delete data.

## Render and lint

`image.tag` is required; CI sets it to the commit's short SHA.

```bash
helm lint helm/belief-be -f helm/belief-be/values-staging.yaml --set image.tag=test
helm lint helm/belief-be -f helm/belief-be/values-prod.yaml --set image.tag=test
helm template belief-be helm/belief-be -f helm/belief-be/values-staging.yaml --set image.tag=test
```

`backend.publicOrigin` has no default, so rendering without an environment's values file fails.

**How a changed Secret reaches the pods.** The pods read `belief-secrets` only at start. The deploy
job passes a hash of the Secret's values as `--set secretChecksum=...`; it becomes the
`checksum/secret` pod annotation, so a new password changes the pod template and Helm rolls the pods.
The hash, not the values, is what lands in the release history. Only the backend gets it:
PostgreSQL reads `POSTGRES_PASSWORD` only when it initialises an empty data directory, so restarting
the database would not change its password. A new database password needs `ALTER USER` first, then
the new Secret.

The chart replaced `k8s/belief-be-deployment.yaml` and `k8s/belief-db-deployment.yaml` (week 13,
H3); rendered for staging it matched them apart from the added Helm labels and the `checksum/config`
annotation, which restarts the pods when a ConfigMap changes.

## Deploying

The pipeline validates the chart (`scripts/validate-helm.sh`), deploys it to staging and offers a manual
production deploy (`scripts/helm-deploy.sh`); see [docs/dev.md](../../docs/dev.md#containers-and-kubernetes).
The first Helm deploy into a namespace adopts the objects kubectl created there (`--take-ownership`,
`--force-conflicts`); after that, a release that does not get ready rolls back by itself.

## Not done yet (week 13 plan)

- H8 step 2: point the backend at `cluster-postgresql-rw` and remove `belief-db` from the chart, once
  the CloudNativePG cluster has imported the staging data.
- Production stays at 1 backend replica until uploads move off the ReadWriteOnce volume (H6).
