// AI assistance: written by Sander Sirge with Claude Code (Anthropic, Dec 2026), then reviewed and
// tested by the developer. See README.md#ai-usage.
//
// Load for a chaos experiment: anonymous reads of the post list at 10 requests per second for four
// minutes. Start the one-minute fault when the second minute begins. The summary shows each minute
// on its own: before, fault, recovery, after. It only reads, in staging too, so both give the same load.
//
//   bash loadtest/run-in-cluster.sh chaos.js --prod
import http from 'k6/http';
import { check } from 'k6';
import exec from 'k6/execution';
import { BASE_URL, requireOwnHost, requireWithinLimits } from './lib.js';

// SMOKE=1 runs a tiny version, to check the script and the target.
const SMOKE = __ENV.SMOKE === '1';
const RATE = SMOKE ? 2 : 10; // requests per second
const DURATION_SECONDS = SMOKE ? 15 : 240;
const VUS = SMOKE ? 5 : 40; // enough for requests of up to 4 s, so a slow site does not lower the rate
const MINUTES = ['1-before', '2-fault', '3-recovery', '4-after'];

requireOwnHost(true);
requireWithinLimits(RATE, VUS);

// The hypothesis as thresholds. k6 lists a tagged part of a metric only if it has a threshold, so the
// recovery minute gets one that always holds: the fault is started by hand and takes a few seconds to
// begin, so it also ends a few seconds into that minute. Those slow requests are not a slow recovery.
const P95 = { '2-fault': 'p(95)<1500', '3-recovery': 'p(95)>=0' };
const thresholds = {};
for (const minute of SMOKE ? MINUTES.slice(0, 1) : MINUTES) {
  thresholds[`http_req_failed{minute:${minute}}`] = ['rate<0.005'];
  thresholds[`http_req_duration{minute:${minute}}`] = [P95[minute] ?? 'p(95)<250'];
}

export const options = {
  scenarios: {
    steady: {
      executor: 'constant-arrival-rate',
      rate: RATE,
      timeUnit: '1s',
      duration: `${DURATION_SECONDS}s`,
      preAllocatedVUs: VUS,
      maxVUs: VUS,
    },
  },
  thresholds,
};

export function setup() {
  console.log(`Target ${BASE_URL}, reads only`);
  const now = Date.now();
  const faultAt = new Date(now + 60000).toISOString().slice(11, 19);
  console.log(`Started ${new Date(now).toISOString()}; ${RATE} req/s for ${DURATION_SECONDS} s.${SMOKE ? '' : ` Start the fault at ${faultAt} UTC.`}`);
}

export default function () {
  const elapsed = Math.floor((Date.now() - exec.scenario.startTime) / 60000);
  const minute = MINUTES[Math.min(elapsed, MINUTES.length - 1)];
  const res = http.get(`${BASE_URL}/api/posts`, { tags: { name: 'list_posts', minute } });
  check(res, { 'expected status': (r) => r.status === 200 });
}

export function teardown() {
  console.log(`Finished ${new Date().toISOString()}`);
}
