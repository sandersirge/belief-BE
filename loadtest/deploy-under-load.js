// AI assistance: written by Sander Sirge with Claude Code (Anthropic, Dec 2026), then reviewed and
// tested by the developer. See README.md#ai-usage.
//
// Deploy under load (week 14 plan, W2/W6): a steady request rate while a rollout runs, to see whether
// users notice. Start it, then trigger the rollout (a deploy pipeline or `kubectl rollout restart
// deployment/belief-be -n <namespace>`) about a minute in. Any failed request fails the run.
// Runs against staging or production; the rate is low enough to be safe on both.
//
//   docker run --rm -i -v "$PWD/loadtest:/loadtest" -e BASE_URL=https://belief-prod.kubernetes.devops.cs.ut.ee \
//     grafana/k6 run /loadtest/deploy-under-load.js
import { BASE_URL, MAX_VUS, oneRequest, prepare, requireOwnHost, requireWithinLimits } from './lib.js';

const RATE = 15; // requests per second
const DURATION_SECONDS = 240;
const VUS = 30;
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
      preAllocatedVUs: 15,
      maxVUs: VUS,
    },
  },
  // The goal is zero failed requests during the rollout.
  thresholds: {
    http_req_failed: ['rate==0'],
    http_req_duration: ['p(95)<1000'],
  },
};

export function setup() {
  const data = prepare(ACCOUNTS);
  console.log(`Target ${BASE_URL}, test accounts k6_${data.run}_*`);
  console.log(`Started ${new Date().toISOString()}; ${RATE} req/s for ${DURATION_SECONDS} s. Trigger the rollout now.`);
  return data;
}

export default function (data) {
  oneRequest(data);
}

export function teardown() {
  console.log(`Finished ${new Date().toISOString()}`);
}
