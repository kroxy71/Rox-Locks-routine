// Rox Locks service worker: phone alerts only ("KingCap's picks are in"). It does not cache pages or data,
// so new builds and fresh picks always come from the network.
self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", e => e.waitUntil(self.clients.claim()));

self.addEventListener("push", e => {
  let m = {};
  try { m = e.data ? e.data.json() : {}; } catch (err) { m = { body: e.data ? e.data.text() : "" }; }
  const title = m.title || "KingCap's picks are in";
  e.waitUntil(self.registration.showNotification(title, {
    body: m.body || "Tap to see them",
    icon: "icon-192.png",
    badge: "icon-192.png",
    tag: m.tag || "rl-picks",
    renotify: true,
    data: { url: m.url || self.registration.scope + "#picks" }
  }));
});

self.addEventListener("notificationclick", e => {
  e.notification.close();
  const url = (e.notification.data && e.notification.data.url) || self.registration.scope;
  e.waitUntil(self.clients.matchAll({ type: "window", includeUncontrolled: true }).then(list => {
    for (const c of list) {
      if (c.url.startsWith(self.registration.scope) && "focus" in c) { c.navigate && c.navigate(url).catch(() => {}); return c.focus(); }
    }
    return self.clients.openWindow(url);
  }));
});
