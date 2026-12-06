# belief-be Helm chart

AI assistance: written by Ralf Andreas Vendel with Claude (Anthropic, Nov 2026), then reviewed and
tested by the developer. See [README.md](../../README.md#ai-usage).

Deploys the BELIEF backend and its PostgreSQL database. One chart serves both environments:
`values.yaml` holds the shared settings, and `values-staging.yaml` / `values-prod.yaml` hold only what
differs. Requires Helm 4.

| Object                                                                           | Name                                                                              |
| -------------------------------------------------------------------------------- | --------------------------------------------------------------------------------- |
| Backend Deployment, Service, ConfigMap                                           | `belief-be`, `belief-be`, `belief-be-config`                                      |
| Backend PodDisruptionBudget (`minAvailable: 1`), only with more than one replica | `belief-be`                                                                       |
| KEDA `ScaledObject`, only with `autoscaling.enabled` (off for now)               | `belief-be`                                                                       |
| CloudNativePG database cluster                                                   | `cluster-postgresql` (2 instances; Services `cluster-postgresql-rw`, `-ro`, `-r`) |

The backend names match the manifests that were in `k8s/`, so the frontend's Nginx (`belief-be:8000`)
keeps working. The backend connects to `cluster-postgresql-rw`, which always leads to the primary.

**Not in the chart, created separately in each namespace:**

- `belief-db-app` (database owner's user name and password; the backend builds `DATABASE_URL` from it)
  and `belief-secrets` (`POSTGRES_PASSWORD`, which the staging import used), written by the deploy job
  from the protected `K8S_POSTGRES_PASSWORD` variable. Secret values never go into values files.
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

**How a changed Secret reaches the pods.** The backend reads the password from `belief-db-app` only
at start. The deploy job passes a hash of it as `--set secretChecksum=...`; it becomes the
`checksum/secret` pod annotation, so a new password changes the pod template and Helm rolls the pods.
The hash, not the value, is what lands in the release history. To change the password, set it in the
database first (`ALTER USER belief PASSWORD ...` on the primary), then update `K8S_POSTGRES_PASSWORD`
and deploy.

The chart replaced `k8s/belief-be-deployment.yaml` and `k8s/belief-db-deployment.yaml` (week 13,
H3); rendered for staging it matched them apart from the added Helm labels and the `checksum/config`
annotation, which restarts the pods when a ConfigMap changes. The old `belief-db` Deployment, Service
and ConfigMap left the chart when the backend moved to CloudNativePG (H8).

## Deploying

The pipeline validates the chart (`scripts/validate-helm.sh`), deploys it to staging and offers a manual
production deploy (`scripts/helm-deploy.sh`); see [docs/dev.md](../../docs/dev.md#containers-and-kubernetes).
The first Helm deploy into a namespace adopts the objects kubectl created there (`--take-ownership`,
`--force-conflicts`); after that, a release that does not get ready rolls back by itself.

## Graceful shutdown and rollout

The backend runs Uvicorn in exec form with a 20-second graceful-shutdown timeout. On pod termination,
the `preStop` hook waits 5 seconds for endpoint removal, then Kubernetes sends SIGTERM. The pod has a
30-second termination grace period for the hook and Uvicorn to finish. Uvicorn handles WebSocket shutdown;
FastAPI lifespan shutdown stops the listener and cleans up the tracked WebSocket workers. `minReadySeconds`
is 5.

The chart defaults to `Recreate`; staging and production override this with two replicas and
`RollingUpdate` (`maxSurge: 1`, `maxUnavailable: 0`) now that H6 shared upload storage is available. The
zero-failed-request `rollout restart` test passed in staging. Both environments therefore also get the
PodDisruptionBudget; both CI Roles have the permission for it.

**Autoscaling** (`autoscaling.*`, off for now) replaces `backend.replicaCount` with a KEDA
`ScaledObject` on the backend's request rate. What has to happen before switching it on is in
[docs/dev.md](../../docs/dev.md#containers-and-kubernetes).

## Not done yet (week 13 plan)

- Database backups are not configured: the cluster has no available object store or VolumeSnapshots.
