/// <reference lib="webworker" />
import { clientsClaim } from "workbox-core";
import { createHandlerBoundToURL, precacheAndRoute } from "workbox-precaching";
import { NavigationRoute, registerRoute } from "workbox-routing";

export function registerFamilyWorker(
  worker: ServiceWorkerGlobalScope,
  manifest: Array<{ revision: string | null; url: string }>,
  familyHome: string,
) {
  void worker.skipWaiting();
  clientsClaim();
  precacheAndRoute(manifest);
  registerRoute(new NavigationRoute(createHandlerBoundToURL("/index.html"), { denylist: [/^\/api\//] }));

  worker.addEventListener("push", (event) => {
    if (!event.data) return;
    try {
      const message = event.data.json() as { title?: string; body?: string };
      if (typeof message.title !== "string") return;
      event.waitUntil(worker.registration.showNotification(message.title, {
        body: typeof message.body === "string" ? message.body : "",
        icon: "/icon-192.png",
      }));
    } catch {
      // Ignore malformed or unsupported payloads.
    }
  });
  worker.addEventListener("notificationclick", (event) => {
    event.notification.close();
    event.waitUntil(worker.clients.openWindow(familyHome));
  });
}
