// AI assistance: written by Sander Sirge with Claude Code (Anthropic, Dec 2026), then reviewed and
// tested by the developer. See README.md#ai-usage.
//
// Stepped load test (week 14 plan, W2/W3): five steps of rising request rate against staging, one
// request per iteration. Each step is a scenario of its own, so k6 reports every step separately
// (tag `step`) and Grafana shows where one replica stops coping. Total running time: 4 min 25 s with
// the 10 s pauses, inside the course's 5 minutes. Staging only.
//
//   docker run --rm -i -v "$PWD/loadtest:/loadtest" grafana/k6 run /loadtest/stepped.js
//   (add `-e SMOKE=1` for a 15-second check at 2 req/s)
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

// SMOKE=1 runs one tiny step, to check the script and the target without using the team's real run.
const SMOKE = __ENV.SMOKE === '1';
const STEPS = SMOKE ? [2] : [5, 10, 20, 30, 40]; // requests per second
const STEP_SECONDS = SMOKE ? 15 : 45;
const PAUSE_SECONDS = 10;
const VUS = 40;
const ACCOUNTS = 10;

requireOwnHost(false);
requireWithinLimits(Math.max(...STEPS), Math.min(VUS, MAX_VUS));

const scenarios = {};
STEPS.forEach((rate, index) => {
  scenarios[`step_${rate}rps`] = {
    executor: 'constant-arrival-rate',
    rate,
    timeUnit: '1s',
    duration: `${STEP_SECONDS}s`,
    startTime: `${index * (STEP_SECONDS + PAUSE_SECONDS)}s`,
    preAllocatedVUs: Math.min(VUS, rate * 2),
    maxVUs: VUS,
    tags: { step: `${rate}rps` },
  };
});

export const options = {
  scenarios,
  // Marks, does not stop: the point of the test is to find where the SLO stops holding.
  thresholds: SLO_THRESHOLDS,
};

export function setup() {
  const data = prepare(ACCOUNTS);
  console.log(`Target ${BASE_URL}, ${READ_ONLY ? 'read-only mix' : `test accounts k6_${data.run}_*`}`);
  console.log(`Started ${new Date().toISOString()}; steps ${STEPS.join(', ')} req/s of ${STEP_SECONDS} s each`);
  return data;
}

export default function (data) {
  oneRequest(data);
}

export function teardown() {
  console.log(`Finished ${new Date().toISOString()}`);
}
