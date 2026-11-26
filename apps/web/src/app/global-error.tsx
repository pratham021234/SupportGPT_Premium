"use client";

export default function GlobalError({
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  return (
    <html lang="en">
      <body className="flex min-h-dvh items-center justify-center bg-canvas px-6 text-ink">
        <main className="max-w-md space-y-4">
          <p className="font-mono text-xs tracking-wider uppercase opacity-60">Critical Error</p>
          <h1 className="text-xl font-semibold">Application recovery required</h1>
          <p className="text-sm opacity-80">The root layout encountered an unrecoverable error.</p>
          <button
            type="button"
            onClick={reset}
            className="rounded-md border border-line px-4 py-2 text-sm font-medium"
          >
            Reload view
          </button>
        </main>
      </body>
    </html>
  );
}
