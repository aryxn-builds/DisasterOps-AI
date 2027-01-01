import type { HistoryEntry, Issue, Version } from "./model";

const databaseName = "disasterops-workbench";
const api = "/api/v1/sim";
export const hosted = process.env.NEXT_PUBLIC_SIM_HOSTED === "1";
type Stores = { versions: Version; history: HistoryEntry };
type HostedHistory = Omit<HistoryEntry, "status"> & {
  status: "completed" | "running" | "failed";
  bundle?: Extract<HistoryEntry, { status: "completed" }>["bundle"];
  error?: string;
};

export class ApiError extends Error {
  constructor(
    message: string,
    readonly issues: Issue[] = [],
    readonly status?: number,
  ) {
    super(message);
  }
}

async function requestOnce<T>(path: string, raw?: string, idempotencyKey?: string): Promise<T> {
  const options: RequestInit = {};
  if (raw !== undefined) {
    options.method = "POST";
    options.headers = {
      "Content-Type": "application/json",
      ...(idempotencyKey ? { "Idempotency-Key": idempotencyKey } : {}),
    };
    options.body = raw;
  } else if (hosted) {
    options.signal = AbortSignal.timeout(15_000);
  }
  const response = await fetch(`${api}${path}`, options);
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    const detail = body?.detail;
    if (Array.isArray(detail))
      throw new ApiError("Review the validation issues below.", detail, response.status);
    throw new ApiError(
      typeof detail === "string"
        ? detail
        : `Request failed (${response.status}).`,
      [],
      response.status,
    );
  }
  return response.json();
}

export async function request<T>(path: string, raw?: string, idempotencyKey?: string): Promise<T> {
  if (!hosted || raw !== undefined) return requestOnce<T>(path, raw, idempotencyKey);

  for (const delay of [400, 1_000]) {
    try {
      return await requestOnce<T>(path);
    } catch (error) {
      const temporary = error instanceof TypeError
        || (error instanceof DOMException && error.name === "TimeoutError")
        || (error instanceof ApiError && [502, 503, 504].includes(error.status ?? 0));
      if (!temporary) throw error;
      await new Promise((resolve) => setTimeout(resolve, delay));
    }
  }
  return requestOnce<T>(path);
}

function openDatabase(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const request = indexedDB.open(databaseName, 1);
    request.onupgradeneeded = () => {
      for (const store of ["versions", "history"])
        request.result.createObjectStore(store, { keyPath: "key" });
    };
    request.onblocked = () =>
      reject(
        new Error("Close other workbench tabs to initialize local storage."),
      );
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error);
  });
}

async function transaction<S extends keyof Stores, T>(
  store: S,
  mode: IDBTransactionMode,
  apply: (store: IDBObjectStore) => IDBRequest<T>,
): Promise<T> {
  const db = await openDatabase();
  try {
    return await new Promise((resolve, reject) => {
      const operation = db.transaction(store, mode);
      const result = apply(operation.objectStore(store));
      operation.oncomplete = () => resolve(result.result);
      operation.onabort = () =>
        reject(
          operation.error ??
            result.error ??
            new Error("Local storage was unavailable."),
        );
    });
  } finally {
    db.close();
  }
}

export async function readLocal<S extends keyof Stores>(
  store: S,
): Promise<Stores[S][]> {
  if (hosted) {
    const records = store === "versions"
      ? await request<Version[]>("/versions")
      : (await request<HostedHistory[]>("/comparisons")).map(historyEntry);
    return records as Stores[S][];
  }
  const records = await transaction<S, Stores[S][]>(store, "readonly", (area) =>
    area.getAll(),
  );
  return records.sort((a, b) => b.created.localeCompare(a.created));
}

export async function saveLocal<S extends keyof Stores>(
  store: S,
  value: Stores[S],
): Promise<Stores[S]> {
  if (hosted) {
    if (store !== "versions") return value;
    const version = value as Version;
    return await request<Stores[S]>("/scenarios", JSON.stringify({
      scenario: version.scenario,
      source: version.source,
      observations_json: version.observations ? JSON.stringify(version.observations) : undefined,
    }));
  }
  await transaction(store, "readwrite", (area) => area.put(value));
  return value;
}

function historyEntry(item: HostedHistory): HistoryEntry {
  const { key, created, title, seed } = item;
  const identity = { key, created, title, seed };
  if (item.status === "completed") {
    return item.bundle ? { ...identity, status: "completed", bundle: item.bundle } : { ...identity, status: "stored" };
  }
  if (item.status === "failed") {
    return { ...identity, status: "failed", error: (item.error ?? "Hosted simulation failed").replaceAll("_", " ") };
  }
  return { ...identity, status: "running" };
}

export async function loadHostedComparison(key: string): Promise<HistoryEntry> {
  return historyEntry(await request<HostedHistory>(`/comparisons/${key}`));
}

export async function readUtf8Json(file: File): Promise<string> {
  const bytes = await file.arrayBuffer();
  try {
    return new TextDecoder("utf-8", { fatal: true, ignoreBOM: true }).decode(
      bytes,
    );
  } catch {
    throw new Error("The JSON file must use valid UTF-8.");
  }
}

export function download(
  filename: string,
  data: unknown,
  type = "application/json",
) {
  const text =
    typeof data === "string" ? data : `${JSON.stringify(data, null, 2)}\n`;
  const url = URL.createObjectURL(new Blob([text], { type }));
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}
