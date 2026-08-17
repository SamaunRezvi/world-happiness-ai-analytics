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

/** Task C3: chart type + column roles auto-selected from a query result's shape. */
export type AiChartType = "bar" | "line" | "scatter" | "table" | "none";

export interface AiChartData {
  chart_type: AiChartType;
  x_column: string | null;
  y_column: string | null;
  series_column: string | null;
  columns: string[];
  records: AggregateRecord[];
  caption: string | null;
  caption_error: string | null;
}

/** Response from POST /api/ai/query -- mirrors backend PipelineResult.to_dict() + chart. */
export interface AiQueryResponse {
  question: string;
  code: string;
  initial_code: string;
  retried: boolean;
  execution_success: boolean;
  execution_error: string | null;
  result: string | null;
  formatted_answer: string | null;
  error: string | null;
  formatting_error: string | null;
  elapsed_seconds: Record<string, number>;
  chart: AiChartData | null;
}

export interface ExportPayload {
  question: string;
  narrative_markdown: string;
  chart_image_base64: string | null;
  chart_caption: string | null;
  filters: {
    yearMin: number;
    yearMax: number;
    regions: string[];
    countries: string[];
  };
}
