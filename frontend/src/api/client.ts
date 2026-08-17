/**
 * Fetch client for the Flask dashboard API. Every chart's data request
 * goes through here, and every request that carries the global filter
 * panel's state goes through `filtersToParams` -- the single place that
 * turns a `FilterState` into query params, so every chart stays in sync
 * with the filter panel by construction (Task C1's core requirement).
 */

import type {
  AggregateResponse,
  AiQueryResponse,
  AnomalyResponse,
  ApiErrorBody,
  ComparativeResponse,
  CorrelationResponse,
  ExportPayload,
  FilterState,
  GroupSpecInput,
  MetaResponse,
  RegressionResponse,
} from "./types";

const API_BASE = import.meta.env.VITE_API_BASE_URL ?? "http://127.0.0.1:5000";

async function fetchJson<T>(path: string, params?: Record<string, string>): Promise<T> {
  const url = new URL(`${API_BASE}${path}`);
  if (params) {
    for (const [key, value] of Object.entries(params)) {
      if (value !== undefined && value !== "") {
        url.searchParams.set(key, value);
      }
    }
  }

  let response: Response;
  try {
    response = await fetch(url.toString());
  } catch {
    throw new Error(`Could not reach the backend at ${API_BASE}. Is the Flask server running?`);
  }

  if (!response.ok) {
    const body = (await response.json().catch(() => ({}) as ApiErrorBody)) as ApiErrorBody;
    throw new Error(body.error ?? `Request failed with status ${response.status}`);
  }

  return response.json() as Promise<T>;
}

async function postJson<T>(path: string, body: unknown): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  } catch {
    throw new Error(`Could not reach the backend at ${API_BASE}. Is the Flask server running?`);
  }

  if (!response.ok) {
    const errorBody = (await response.json().catch(() => ({}) as ApiErrorBody)) as ApiErrorBody;
    throw new Error(errorBody.error ?? `Request failed with status ${response.status}`);
  }

  return response.json() as Promise<T>;
}

/** POST that returns a downloadable file (PDF/Word export) instead of JSON. */
async function postForBlob(path: string, body: unknown): Promise<Blob> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  } catch {
    throw new Error(`Could not reach the backend at ${API_BASE}. Is the Flask server running?`);
  }

  if (!response.ok) {
    const errorBody = (await response.json().catch(() => ({}) as ApiErrorBody)) as ApiErrorBody;
    throw new Error(errorBody.error ?? `Export failed with status ${response.status}`);
  }

  return response.blob();
}

function filtersToParams(filters?: FilterState): Record<string, string> {
  if (!filters) return {};
  const params: Record<string, string> = {
    year_min: String(filters.yearMin),
    year_max: String(filters.yearMax),
  };
  if (filters.regions.length > 0) params.region = filters.regions.join(",");
  if (filters.countries.length > 0) params.country = filters.countries.join(",");
  return params;
}

export function fetchMeta(): Promise<MetaResponse> {
  return fetchJson<MetaResponse>("/api/meta");
}

export interface AggregateOptions {
  groupBy: string[];
  /** Column name -> aggregation function (e.g. { "Happiness Score": "mean" }). */
  metrics: Record<string, string>;
  filters?: FilterState;
  /** Override the filters' region, e.g. for a drill-down into one specific region. */
  regionOverride?: string;
  orderBy?: string;
  descending?: boolean;
  limit?: number;
}

export function fetchAggregate(opts: AggregateOptions): Promise<AggregateResponse> {
  const metricsStr = Object.entries(opts.metrics)
    .map(([column, agg]) => `${column}:${agg}`)
    .join(",");

  const params: Record<string, string> = {
    group_by: opts.groupBy.join(","),
    metrics: metricsStr,
    ...filtersToParams(opts.filters),
  };
  if (opts.regionOverride) params.region = opts.regionOverride;
  if (opts.orderBy) params.order_by = opts.orderBy;
  if (opts.descending === false) params.descending = "false";
  if (opts.limit) params.limit = String(opts.limit);

  return fetchJson<AggregateResponse>("/api/data/aggregate", params);
}

export function fetchCorrelation(filters?: FilterState): Promise<CorrelationResponse> {
  return fetchJson<CorrelationResponse>("/api/data/correlation", filtersToParams(filters));
}

export function fetchRegression(x: string, y: string, filters?: FilterState): Promise<RegressionResponse> {
  return fetchJson<RegressionResponse>("/api/data/regression", { x, y, ...filtersToParams(filters) });
}

/** Task C3: run one natural-language question through the LLM pipeline, filtered by the current global filter state. */
export function postAiQuery(question: string, filters: FilterState): Promise<AiQueryResponse> {
  return postJson<AiQueryResponse>("/api/ai/query", {
    question,
    region: filters.regions,
    country: filters.countries,
    year_min: filters.yearMin,
    year_max: filters.yearMax,
  });
}

/** Task B4/C3: clear the server-side conversation memory (session reset). */
export function postAiReset(): Promise<{ status: string }> {
  return postJson<{ status: string }>("/api/ai/reset", {});
}

/** Task C4: export the current AI Assistant response as a PDF download. */
export function exportPdf(payload: ExportPayload): Promise<Blob> {
  return postForBlob("/api/export/pdf", payload);
}

/** Task C4: export the current AI Assistant response as a Word (.docx) download. */
export function exportDocx(payload: ExportPayload): Promise<Blob> {
  return postForBlob("/api/export/docx", payload);
}

/** Task D1: compare two user-defined subsets across every numeric wellbeing metric. */
export function postComparativeAnalysis(groupA: GroupSpecInput, groupB: GroupSpecInput): Promise<ComparativeResponse> {
  return postJson<ComparativeResponse>("/api/comparative", { group_a: groupA, group_b: groupB });
}

/** Task D2: scan one numeric metric for IQR outliers, with LLM explanations for the top N. */
export function fetchAnomalyScan(column: string): Promise<AnomalyResponse> {
  return fetchJson<AnomalyResponse>("/api/anomaly", { column });
}
