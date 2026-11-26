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

The rendered staging output matches `k8s/belief-be-deployment.yaml` and
`k8s/belief-db-deployment.yaml` apart from the added Helm labels and the `checksum/config`
annotation, which restarts the pods when a ConfigMap changes.

## Not done yet (week 13 plan)

- The pipeline still deploys `k8s/` with `kubectl apply` (H3 switches it to
  `helm upgrade --install --rollback-on-failure`). The objects in staging were created by kubectl, so
  the first Helm deploy must adopt them, for example with `--take-ownership`.
- Production hostname in `values-prod.yaml` is a placeholder until the team picks one.
- Production stays at 1 backend replica until uploads move off the ReadWriteOnce volume (H6).
