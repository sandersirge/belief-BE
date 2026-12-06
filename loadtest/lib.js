// AI assistance: written by Sander Sirge with Claude Code (Anthropic, Dec 2026), then reviewed and
// tested by the developer. See README.md#ai-usage.
//
// Shared parts of the k6 load tests (week 14 plan, W2): the target check, the test accounts and the
// request mix. Each script sends one request per iteration, so the arrival rate is the request rate.
import http from 'k6/http';
import { check, fail } from 'k6';

export const BASE_URL = (__ENV.BASE_URL || 'https://belief.kubernetes.devops.cs.ut.ee').replace(/\/+$/, '');

// The course rules: only our own hostnames, at most 50 requests per second and 50 virtual users.
const OWN_HOSTS = ['belief.kubernetes.devops.cs.ut.ee', 'belief-prod.kubernetes.devops.cs.ut.ee'];
export const MAX_RPS = 50;
export const MAX_VUS = 50;

// Production gets a read-only mix: no accounts, posts or votes are created in its database. READ_ONLY=1
// does the same anywhere else.
const TARGET_HOST = BASE_URL.replace(/^https?:\/\//, '').split('/')[0];
export const READ_ONLY = TARGET_HOST.startsWith('belief-prod') || __ENV.READ_ONLY === '1';

// Our service level objective: the 95th percentile of reads and votes under 250 ms, under 1 % failed
// requests. Writes (account and post creation) have no objective yet. The thresholds look at named
// requests, so the one-off account registrations in setup do not count against them.
export const SLO_THRESHOLDS = {
  http_req_failed: ['rate<0.01'],
  'http_req_duration{name:list_posts}': ['p(95)<250'],
  'http_req_duration{name:vote}': ['p(95)<250'],
};

/** Stops the run before any request (this runs in k6's init stage) if the target is not ours. */
export function requireOwnHost(allowProd) {
  const host = BASE_URL.replace(/^https?:\/\//, '').split('/')[0];
  if (!OWN_HOSTS.includes(host)) {
    throw new Error(`BASE_URL ${BASE_URL} is not one of our own hostnames: ${OWN_HOSTS.join(', ')}`);
  }
  if (host.startsWith('belief-prod') && !allowProd) {
    throw new Error('This script is a stress test: the course allows those on staging only.');
  }
}

/** Fails if a script asks for more than the course allows. */
export function requireWithinLimits(peakRps, vus) {
  if (peakRps > MAX_RPS || vus > MAX_VUS) {
    throw new Error(`Peak ${peakRps} req/s with ${vus} VUs is over the limit (${MAX_RPS} req/s, ${MAX_VUS} VUs)`);
  }
}

function randomString(length) {
  const alphabet = 'abcdefghijklmnopqrstuvwxyz0123456789';
  let out = '';
  for (let i = 0; i < length; i++) out += alphabet[Math.floor(Math.random() * alphabet.length)];
  return out;
}

const json = { headers: { 'Content-Type': 'application/json' } };

/**
 * Registers the test accounts and returns what the iterations need: one session cookie per account
 * and the ids of some existing posts to vote on. The accounts and their password exist only for this
 * run; the password is not stored anywhere. In read-only mode nothing is created and nothing is returned
 * but the flag.
 */
export function prepare(accountCount) {
  if (READ_ONLY) return { readOnly: true, run: 'none' };
  const run = randomString(6);
  // Meets the password rules (lowercase, uppercase, digit, symbol, 8+ characters).
  const password = `Aa1!${randomString(16)}`;
  const cookies = [];
  for (let i = 0; i < accountCount; i++) {
    const res = http.post(
      `${BASE_URL}/api/auth/register`,
      JSON.stringify({ username: `k6_${run}_${i}`, password }),
      { ...json, tags: { name: 'setup' } },
    );
    if (!check(res, { 'registered a test account': (r) => r.status === 201 })) {
      fail(`Could not register a test account: HTTP ${res.status}`);
    }
    const [name, [cookie]] = Object.entries(res.cookies)[0];
    cookies.push(`${name}=${cookie.value}`);
  }

  // Something to vote on: reuse the newest posts, and add a few if the environment is nearly empty.
  let ids = listPostIds(cookies[0]);
  for (let i = 0; ids.length < 5 && i < 5; i++) {
    createPost(cookies[0], 'setup');
    ids = listPostIds(cookies[0]);
  }
  return { cookies, postIds: ids.slice(0, 20), run };
}

function listPostIds(cookie) {
  const res = http.get(`${BASE_URL}/api/posts`, { headers: { Cookie: cookie }, tags: { name: 'setup' } });
  return res.status === 200 ? res.json().map((post) => post.id) : [];
}

function createPost(cookie, name) {
  // A multipart body without a file: title and content only. The title marks the post as test data.
  return http.post(
    `${BASE_URL}/api/posts`,
    { title: `k6 load test ${new Date().toISOString()}`, content: 'Created by the k6 load test.' },
    { headers: { Cookie: cookie }, tags: { name } },
  );
}

/**
 * One request of the mix. A visitor mostly reads the list; some votes; very few write. Because the
 * list returns every post, it grows heavier as the test creates posts, which is part of what we measure.
 */
export function oneRequest(data) {
  if (data.readOnly) {
    // The post list is public, so no account is needed.
    check(http.get(`${BASE_URL}/api/posts`, { tags: { name: 'list_posts' } }), {
      'expected status': (r) => r.status === 200,
    });
    return;
  }
  const cookie = data.cookies[Math.floor(Math.random() * data.cookies.length)];
  const headers = { Cookie: cookie };
  const roll = Math.random();
  let res;
  let expected = 200;
  if (roll < 0.8) {
    res = http.get(`${BASE_URL}/api/posts`, { headers, tags: { name: 'list_posts' } });
  } else if (roll < 0.98) {
    const id = data.postIds[Math.floor(Math.random() * data.postIds.length)];
    const direction = Math.random() < 0.5 ? 'upvote' : 'downvote';
    res = http.post(`${BASE_URL}/api/posts/${id}/${direction}`, null, { headers, tags: { name: 'vote' } });
  } else {
    res = createPost(cookie, 'create_post');
    expected = 201;
  }
  check(res, { 'expected status': (r) => r.status === expected });
}
