"use client";

import { Component, useEffect, type ErrorInfo, type ReactNode } from "react";
import { usePathname } from "next/navigation";
import { logClientEvent, logClientTimeout } from "@/lib/categorized-logger";

const SLOW_REQUEST_MS = 30_000;

function labelFor(element: Element): string {
  const explicit = element.getAttribute("data-log-label");
  const aria = element.getAttribute("aria-label");
  const text = (element.textContent ?? "").replace(/\s+/g, " ").trim();
  return (explicit || aria || text || element.tagName.toLowerCase()).slice(0, 120);
}

/**
 * Logs page views, button activations, browser failures, and slow API calls.
 * Lives once in the root layout so no page can forget to instrument itself.
 */
export function ObservabilityProvider({ children }: { children: ReactNode }) {
  const pathname = usePathname();

  useEffect(() => {
    logClientEvent("ui/page", "OK", "page_view", { path: pathname });
  }, [pathname]);

  useEffect(() => {
    const onClick = (event: MouseEvent) => {
      const target = event.target;
      if (!(target instanceof Element)) return;
      const control = target.closest("button, [role='button']");
      if (!control) return;
      logClientEvent("ui/button", "OK", "button_click", {
        label: labelFor(control),
        path: pathname,
      });
    };
    document.addEventListener("click", onClick, true);
    return () => document.removeEventListener("click", onClick, true);
  }, [pathname]);

  useEffect(() => {
    const onError = (event: ErrorEvent) => {
      logClientEvent("ui/error", "ERROR", "window_error", {
        message: event.message,
        source: event.filename,
        line: event.lineno,
        path: pathname,
      });
    };
    const onRejection = (event: PromiseRejectionEvent) => {
      const reason = event.reason instanceof Error ? event.reason.message : String(event.reason);
      logClientEvent("ui/error", "ERROR", "unhandled_rejection", {
        reason,
        path: pathname,
      });
    };
    window.addEventListener("error", onError);
    window.addEventListener("unhandledrejection", onRejection);
    return () => {
      window.removeEventListener("error", onError);
      window.removeEventListener("unhandledrejection", onRejection);
    };
  }, [pathname]);

  useEffect(() => {
    const original = window.fetch.bind(window);
    window.fetch = async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (!url.includes("/api/") || url.includes("/api/logs")) {
        return original(input, init);
      }
      const started = Date.now();
      let timeoutLogged = false;
      const watchdog = window.setTimeout(() => {
        timeoutLogged = true;
        logClientTimeout("ui/request", "request_timeout", SLOW_REQUEST_MS / 1000, {
          url,
          path: pathname,
        });
      }, SLOW_REQUEST_MS);
      try {
        const response = await original(input, init);
        window.clearTimeout(watchdog);
        logClientEvent(
          "ui/request",
          response.ok ? "OK" : "ERROR",
          response.ok ? "request_ok" : "request_failed",
          {
            url,
            status: response.status,
            duration_ms: Date.now() - started,
            path: pathname,
          },
        );
        return response;
      } catch (error) {
        window.clearTimeout(watchdog);
        logClientEvent("ui/request", "ERROR", "request_error", {
          url,
          error: error instanceof Error ? error.message : String(error),
          duration_ms: Date.now() - started,
          path: pathname,
          timeout: timeoutLogged,
        });
        throw error;
      }
    };
    return () => {
      window.fetch = original;
    };
  }, [pathname]);

  return <>{children}</>;
}

export class UiErrorBoundary extends Component<
  { children: ReactNode },
  { failed: boolean }
> {
  state = { failed: false };

  static getDerivedStateFromError(): { failed: boolean } {
    return { failed: true };
  }

  componentDidCatch(error: Error, info: ErrorInfo): void {
    logClientEvent("ui/page", "ERROR", "page_render_failed", {
      error: error.message,
      component_stack: info.componentStack?.slice(0, 1000),
      path: typeof window === "undefined" ? "" : window.location.pathname,
    });
  }

  render(): ReactNode {
    if (this.state.failed) {
      return (
        <main className="p-8 text-sm text-red-400">
          This page failed to render. The failure was logged to{" "}
          <code>logs/ui/page/ERROR/</code>.
          <button
            type="button"
            className="ml-3 underline"
            onClick={() => this.setState({ failed: false })}
          >
            Retry
          </button>
        </main>
      );
    }
    return this.props.children;
  }
}
