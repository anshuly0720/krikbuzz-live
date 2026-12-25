/*
 * Runs in the browser next to the site, even when no page is open. It does two things:
 * 1. keeps the pages, so the site opens without a connection (the last scorecard itself is
 *    saved by lib/saved.ts)
 * 2. shows the wicket alerts that our server sends
 *
 * It never touches /api or /ws. Scores, logins, chat and answers always come from the server,
 * so an old copy can never be mistaken for the live match.
 */
const CACHE = "krikbuzz-v1";
const PAGES = ["/", "/match/demo/"];
const PATIENCE = 4000; // ms a page may take on a bad connection before the kept one is shown

self.addEventListener("install", (event) => {
  event.waitUntil(
    Promise.all(PAGES.map((path) => fetch(path).then((response) => keepPage(path, response)))).then(
      () => self.skipWaiting(),
    ),
  );
});

self.addEventListener("activate", (event) => {
  async function takeOver() {
    for (const name of await caches.keys()) if (name !== CACHE) await caches.delete(name);
    await self.clients.claim();
  }
  event.waitUntil(takeOver());
});

self.addEventListener("fetch", (event) => {
  const { request } = event;
  const url = new URL(request.url);
  if (request.method !== "GET" || url.origin !== self.location.origin) return;
  if (url.pathname.startsWith("/api/")) return;
  if (url.pathname.startsWith("/_next/static/")) event.respondWith(file(request));
  else if (request.mode === "navigate") event.respondWith(page(event, url.pathname));
});

/** The names of these files change with their content, so a kept copy is always right. */
async function file(request) {
  const cache = await caches.open(CACHE);
  const kept = await cache.match(request);
  if (kept) return kept;
  const response = await fetch(request);
  if (response.ok) await cache.put(request, response.clone());
  return response;
}

/** Pages come from the server, so a new version shows up at once. Without one: the kept copy. */
async function page(event, path) {
  const answer = fetch(event.request);
  event.waitUntil(answer.then((response) => keepPage(path, response.clone())).catch(() => {}));
  const kept = await caches.match(path);
  if (!kept) return answer;
  const tooSlow = new Promise((resolve) => setTimeout(resolve, PATIENCE, kept));
  return Promise.race([answer, tooSlow]).catch(() => kept);
}

const filesOf = (html) => new Set(html.match(/\/_next\/static\/[\w./~-]+/g));

let queue = Promise.resolve();

/** One page after the other. Otherwise, tidying up after one could drop files of the next. */
function keepPage(path, response) {
  const done = queue.then(() => keep(path, response));
  queue = done.catch(() => {});
  return done;
}

/** Keeps a page with all its scripts, styles and fonts, and drops files no kept page needs. */
async function keep(path, response) {
  if (!response.ok || response.redirected) return;
  const cache = await caches.open(CACHE);
  const html = await response.clone().text();
  for (const name of filesOf(html)) if (!(await cache.match(name))) await cache.add(name);
  await cache.put(path, response);

  const needed = new Set();
  const names = (await cache.keys()).map((request) => new URL(request.url).pathname);
  for (const name of names) {
    if (name.startsWith("/_next/")) continue;
    for (const used of filesOf(await (await cache.match(name)).text())) needed.add(used);
  }
  for (const name of names)
    if (name.startsWith("/_next/") && !needed.has(name)) await cache.delete(name);
}

self.addEventListener("push", (event) => {
  const { title, body, url } = event.data.json();
  event.waitUntil(
    self.registration.showNotification(title, {
      body,
      icon: "/icon-192.png",
      badge: "/badge-96.png",
      tag: "wicket", // a new alert replaces the one before, so they never pile up
      renotify: true,
      data: { url },
    }),
  );
});

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const { url } = event.notification.data;
  async function open() {
    const windows = await self.clients.matchAll({ type: "window", includeUncontrolled: true });
    const match = windows.find((client) => new URL(client.url).pathname === url);
    return match ? match.focus() : self.clients.openWindow(url);
  }
  event.waitUntil(open());
});
