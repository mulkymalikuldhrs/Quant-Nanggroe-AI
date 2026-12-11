"use client";

import { useEffect } from "react";

export default function ErrorRoute({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  useEffect(() => {
    // The boundary is the last place the failure is visible; do not swallow it.
    console.error("route_error", { message: error.message, digest: error.digest });
  }, [error]);

  return (
    <main className="flex min-h-[50vh] items-center justify-center p-6" role="alert">
      <div className="max-w-md rounded-xl border border-red-500/30 bg-red-500/5 p-5 font-mono text-sm">
        <p className="text-red-300">This route failed to render.</p>
        <p className="mt-2 break-words text-xs text-white/50">{error.message}</p>
        {error.digest && <p className="mt-1 text-xs text-white/40">digest {error.digest}</p>}
        <p className="mt-3 text-xs text-white/50">
          No data was substituted. Retry the route; if it fails again, check the API and logs.
        </p>
        <button
          type="button"
          onClick={reset}
          className="mt-4 rounded border border-red-500/40 px-3 py-1 text-xs text-red-200 hover:bg-red-500/10 focus-visible:outline focus-visible:outline-2 focus-visible:outline-red-400"
        >
          Retry
        </button>
      </div>
    </main>
  );
}
