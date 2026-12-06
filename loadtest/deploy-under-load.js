// AI assistance: written by Sander Sirge with Claude Code (Anthropic, Dec 2026), then reviewed and
// tested by the developer. See README.md#ai-usage.
//
// Deploy under load (week 14 plan, W2/W6): a steady request rate while a rollout runs, to see whether
// users notice. Start it, then trigger the rollout (a deploy pipeline or `kubectl rollout restart
// deployment/belief-be -n <namespace>`) about a minute in. Any failed request fails the run.
// Runs against staging or production; the rate is low enough to be safe on both. On production it
// only reads the post list (see READ_ONLY in lib.js).
//
//   docker run --rm -i -v "$PWD/loadtest:/loadtest" -e BASE_URL=https://belief-prod.kubernetes.devops.cs.ut.ee \
//     grafana/k6 run /loadtest/deploy-under-load.js
//   (add `-e SMOKE=1` for a 15-second check at 2 req/s, which needs no rollout)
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
const RATE = SMOKE ? 2 : 15; // requests per second
const DURATION_SECONDS = SMOKE ? 15 : 240;
const VUS = SMOKE ? 5 : 30;
const ACCOUNTS = 5;

requireOwnHost(true);
requireWithinLimits(RATE, Math.min(VUS, MAX_VUS));

export const options = {
  scenarios: {
    steady: {
      executor: 'constant-arrival-rate',
      rate: RATE,
      timeUnit: '1s',
      duration: `${DURATION_SECONDS}s`,
      preAllocatedVUs: Math.min(15, VUS),
      maxVUs: VUS,
    },
  },
  // The goal is zero failed requests during the rollout, and the SLO's latency.
  thresholds: { ...SLO_THRESHOLDS, http_req_failed: ['rate==0'] },
};

export function setup() {
  const data = prepare(ACCOUNTS);
  console.log(`Target ${BASE_URL}, ${READ_ONLY ? 'read-only mix' : `test accounts k6_${data.run}_*`}`);
  console.log(`Started ${new Date().toISOString()}; ${RATE} req/s for ${DURATION_SECONDS} s.${SMOKE ? '' : ' Trigger the rollout now.'}`);
  return data;
}

export default function (data) {
  oneRequest(data);
}

export function teardown() {
  console.log(`Finished ${new Date().toISOString()}`);
}
