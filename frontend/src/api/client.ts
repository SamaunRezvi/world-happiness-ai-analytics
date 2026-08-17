/**
 * Fetch client for the Flask dashboard API. Every chart's data request
 * goes through here, and every request that carries the global filter
 * panel's state goes through `filtersToParams` -- the single place that
 * turns a `FilterState` into query params, so every chart stays in sync
 * with the filter panel by construction (Task C1's core requirement).
 */

import type {
  AggregateResponse,
  ApiErrorBody,
  CorrelationResponse,
  FilterState,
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
