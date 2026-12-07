// AI assistance: written by Sander Sirge with Claude Code (Anthropic, Dec 2026), then reviewed and
// tested by the developer. See README.md#ai-usage.
//
// Spike (week 14 plan, W5/W6): a quiet minute, then a sudden jump to 45 requests per second held for
// two and a half minutes, then quiet again. It shows how fast KEDA adds backend replicas and what the
// users see until the new pods are Ready. With a target of 10 req/s per replica, 45 req/s asks for the
// maximum of 5. Total 4 minutes. Runs against staging (W5) and production (W6, the analysis's
// section 4); on production it only reads the post list (READ_ONLY in lib.js).
//
//   docker run --rm -i -v "$PWD/loadtest:/loadtest" grafana/k6 run /loadtest/spike.js
//   (add `-e SMOKE=1` for a 15-second check at 2 req/s, and -e BASE_URL=... for production)
//
// Run it in the cluster (bash loadtest/run-in-cluster.sh spike.js), not from a laptop: the first
// staging run measured the laptop's connection. Watch the autoscaler and pods until a few minutes after
// the end (the HPA waits 300 s before it removes pods; docs/dev.md has the watch loop). When answers slow
// down, the 50 VUs are all waiting and k6 skips requests: read dropped_iterations and the served rate.
import {
  BASE_URL,
  MAX_VUS,
  READ_ONLY,
  SLO_THRESHOLDS,
  oneRequest,
  prepare,
  requireOwnHost,
  requireWithinLimits,
} from './lib.js';

// SMOKE=1 runs a tiny version, to check the script and the target without using the team's real run.
const SMOKE = __ENV.SMOKE === '1';
const QUIET_RPS = SMOKE ? 2 : 5;
const SPIKE_RPS = SMOKE ? 2 : 45;
const QUIET_SECONDS = SMOKE ? 5 : 60;
const SPIKE_SECONDS = SMOKE ? 5 : 150;
const VUS = SMOKE ? 5 : 50;
const ACCOUNTS = 10;

requireOwnHost(true);
requireWithinLimits(SPIKE_RPS, Math.min(VUS, MAX_VUS));

export const options = {
  scenarios: {
    spike: {
      executor: 'ramping-arrival-rate',
      startRate: QUIET_RPS,
      timeUnit: '1s',
      preAllocatedVUs: Math.min(20, VUS),
      maxVUs: VUS,
      stages: [
        { target: QUIET_RPS, duration: `${QUIET_SECONDS}s` }, // before: what 2 replicas handle easily
        { target: SPIKE_RPS, duration: SMOKE ? '1s' : '10s' }, // the jump
        { target: SPIKE_RPS, duration: `${SPIKE_SECONDS}s` }, // held while KEDA scales out
        { target: QUIET_RPS, duration: SMOKE ? '1s' : '10s' }, // the drop
        { target: QUIET_RPS, duration: SMOKE ? '3s' : '10s' }, // after
      ],
    },
  },
  // Marks, does not stop: the point is to see what the spike costs until the new replicas are Ready.
  thresholds: SLO_THRESHOLDS,
};

export function setup() {
  const data = prepare(ACCOUNTS);
  const start = Date.now();
  const spikeAt = new Date(start + QUIET_SECONDS * 1000).toISOString();
  console.log(`Target ${BASE_URL}, ${READ_ONLY ? 'read-only mix' : `test accounts k6_${data.run}_*`}`);
  console.log(
    `Started ${new Date(start).toISOString()}; ${QUIET_RPS} req/s, spike to ${SPIKE_RPS} req/s at ${spikeAt}`,
  );
  return data;
}

export default function (data) {
  oneRequest(data);
}

export function teardown() {
  console.log(`Finished ${new Date().toISOString()}`);
}
