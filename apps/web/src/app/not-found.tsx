import Link from "next/link";

export default function NotFound() {
  return (
    <main className="mx-auto flex min-h-dvh max-w-xl flex-col items-start justify-center gap-4 px-6 py-16">
      <p className="font-mono text-xs tracking-wider text-ink-muted uppercase">404 — Not Found</p>
      <h1 className="text-2xl font-semibold tracking-tight">Route not found</h1>
      <p className="text-sm leading-relaxed text-ink-secondary">
        The requested route does not exist in the current technical foundation.
      </p>
      <Link
        href="/"
        className="rounded-md border border-line bg-surface px-4 py-2 text-sm font-medium transition-colors hover:bg-muted"
      >
        Return to verification root
      </Link>
    </main>
  );
}
