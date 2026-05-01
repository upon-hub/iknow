import { apiFetch } from "@/lib/api";

type Health = {
  db: "ok" | "skipped" | "error";
  redis: "ok" | "skipped" | "error";
  llm: "ok" | "skipped" | "error";
  environment: string;
};

async function getHealth(): Promise<Health | { error: string }> {
  try {
    return await apiFetch<Health>("/healthz", { cache: "no-store" });
  } catch (err) {
    return { error: err instanceof Error ? err.message : String(err) };
  }
}

const STATUS_COLOUR: Record<string, string> = {
  ok: "text-green-600",
  skipped: "text-amber-600",
  error: "text-red-600",
};

export default async function Page() {
  const result = await getHealth();
  const isError = "error" in result;

  return (
    <main className="mx-auto max-w-2xl p-8 font-mono text-sm">
      <h1 className="text-xl font-semibold mb-1">EduTutor — Phase 0</h1>
      <p className="text-neutral-500 mb-6">Frontend ↔ API smoke check</p>

      {isError ? (
        <div>
          <p className="text-red-600 mb-2">Could not reach API</p>
          <pre className="bg-neutral-100 dark:bg-neutral-900 p-3 rounded text-xs whitespace-pre-wrap">
            {result.error}
          </pre>
          <p className="mt-3 text-neutral-500 text-xs">
            Run <code>pnpm dev:api</code> in another terminal, then refresh.
          </p>
        </div>
      ) : (
        <dl className="grid grid-cols-[8rem_1fr] gap-y-2">
          <dt className="text-neutral-500">environment</dt>
          <dd>{result.environment}</dd>
          <dt className="text-neutral-500">db</dt>
          <dd className={STATUS_COLOUR[result.db]}>{result.db}</dd>
          <dt className="text-neutral-500">redis</dt>
          <dd className={STATUS_COLOUR[result.redis]}>{result.redis}</dd>
          <dt className="text-neutral-500">llm</dt>
          <dd className={STATUS_COLOUR[result.llm]}>{result.llm}</dd>
        </dl>
      )}
    </main>
  );
}
