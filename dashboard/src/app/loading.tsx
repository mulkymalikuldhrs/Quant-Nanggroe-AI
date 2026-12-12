export default function Loading() {
  return (
    <main className="flex min-h-[50vh] items-center justify-center p-6" aria-busy="true" aria-live="polite">
      <div className="flex items-center gap-3 font-mono text-sm text-white/60">
        <span className="h-3 w-3 animate-pulse rounded-full bg-amber-500" aria-hidden="true" />
        <span>Loading route…</span>
      </div>
    </main>
  );
}
