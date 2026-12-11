"use client";

import { useEffect } from "react";

/**
 * Registers the app-shell service worker. Registration is skipped outside
 * production and inside cross-origin iframes (the test runner), because a
 * worker in dev can serve a stale document over the HMR server.
 */
export function PwaProvider() {
  useEffect(() => {
    if (process.env.NODE_ENV !== "production") return;
    if (typeof navigator === "undefined" || !("serviceWorker" in navigator)) return;
    if (window.self !== window.top) return;
    const register = () => {
      navigator.serviceWorker.register("/sw.js", { scope: "/" }).catch(() => {
        // A failed registration degrades installability only; the console
        // remains fully usable and the failure is visible in devtools.
      });
    };
    if (document.readyState === "complete") register();
    else window.addEventListener("load", register, { once: true });
  }, []);
  return null;
}
