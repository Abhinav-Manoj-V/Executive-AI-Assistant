export type Dependency = "postgres" | "qdrant" | "n8n";
type ServiceStatus = "ready" | "unavailable";

export type Readiness =
  | { status: "ready" | "degraded"; checks: Record<Dependency, ServiceStatus> }
  | { status: "offline" };

export const dependencies: ReadonlyArray<readonly [Dependency, string]> = [
  ["postgres", "PostgreSQL"],
  ["qdrant", "Qdrant"],
  ["n8n", "n8n"],
];

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

function isStatus(value: unknown): value is ServiceStatus {
  return value === "ready" || value === "unavailable";
}

export async function getReadiness(): Promise<Readiness> {
  const backend = process.env.BACKEND_URL ?? "http://127.0.0.1:8000";

  try {
    const response = await fetch(new URL("/health/ready", backend), {
      cache: "no-store",
      signal: AbortSignal.timeout(4500),
    });
    if (response.status !== 200 && response.status !== 503) return { status: "offline" };

    const body: unknown = await response.json();
    if (!isRecord(body) || !isRecord(body.checks)) return { status: "offline" };
    const { postgres, qdrant, n8n } = body.checks;
    if (!isStatus(postgres) || !isStatus(qdrant) || !isStatus(n8n)) {
      return { status: "offline" };
    }

    const status = postgres === qdrant && qdrant === n8n && n8n === "ready"
      ? "ready"
      : "degraded";

    if (status !== body.status || response.ok !== (status === "ready")) {
      return { status: "offline" };
    }
    return { status, checks: { postgres, qdrant, n8n } };
  } catch {
    return { status: "offline" };
  }
}
