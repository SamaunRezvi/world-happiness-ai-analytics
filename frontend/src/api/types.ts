/** Shared types for the dashboard API responses and filter state. */

export interface MetaResponse {
  regions: string[];
  countries: string[];
  year_min: number;
  year_max: number;
  metrics: string[];
  column_notes: Record<string, string>;
  row_count: number;
}

export interface FilterState {
  yearMin: number;
  yearMax: number;
  regions: string[];
  countries: string[];
}

export type AggregateRecord = Record<string, string | number | null>;

export interface AggregateResponse {
  records: AggregateRecord[];
  execution_time_ms: number;
}

export interface CorrelationResponse {
  columns: string[];
  matrix: number[][];
  n: number;
}

export interface RegressionPoint {
  x: number;
  y: number;
}

export interface RegressionLinePoint {
  x: number;
  y: number;
  y_lower: number;
  y_upper: number;
}

export interface RegressionResponse {
  x_column: string;
  y_column: string;
  slope: number;
  intercept: number;
  r_value: number;
  r_squared: number;
  p_value: number;
  n: number;
  points: RegressionPoint[];
  line: RegressionLinePoint[];
}

export interface ApiErrorBody {
  error: string;
}
