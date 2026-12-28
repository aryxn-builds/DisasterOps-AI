import type { HistoryEntry, Issue, Version } from "./model";

const databaseName = "disasterops-workbench";
const api = "/api/v1/sim";
type Stores = { versions: Version; history: HistoryEntry };

export class ApiError extends Error {
  constructor(
    message: string,
    readonly issues: Issue[] = [],
  ) {
    super(message);
  }
}

export async function request<T>(path: string, raw?: string): Promise<T> {
  const response = await fetch(
    `${api}${path}`,
    raw === undefined
      ? undefined
      : {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: raw,
        },
  );
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    const detail = body?.detail;
    if (Array.isArray(detail))
      throw new ApiError("Review the validation issues below.", detail);
    throw new ApiError(
      typeof detail === "string"
        ? detail
        : `Request failed (${response.status}).`,
    );
  }
  return response.json();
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
  const records = await transaction<S, Stores[S][]>(store, "readonly", (area) =>
    area.getAll(),
  );
  return records.sort((a, b) => b.created.localeCompare(a.created));
}

export async function saveLocal<S extends keyof Stores>(
  store: S,
  value: Stores[S],
): Promise<void> {
  await transaction(store, "readwrite", (area) => area.put(value));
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
