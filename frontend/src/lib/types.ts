export type ColumnType = "integer" | "float" | "boolean" | "date" | "datetime" | "text";

export interface Column {
  name: string;
  original: string;
  type: ColumnType;
}

export interface ColumnProfile extends Column {
  role: string;
  non_null: number;
  nulls: number;
  null_pct: number;
  distinct: number;
  min?: number | string | null;
  max?: number | string | null;
  mean?: number | null;
  std?: number | null;
  p25?: number | null;
  p50?: number | null;
  p75?: number | null;
  avglen?: number | null;
  maxlen?: number | null;
  top_values?: { value: string; count: number }[];
  histogram?: { bin: string; count: number }[];
}

export interface Profile {
  row_count: number;
  column_count: number;
  duplicate_rows: number;
  columns: ColumnProfile[];
}

export type ChartType = "bar" | "line" | "pie" | "scatter" | "kpi";

export interface Chart {
  type: ChartType;
  x?: string;
  y?: string[];
  data?: Record<string, unknown>[];
  xLabel?: string;
  yLabel?: string;
}

export interface Insight {
  id: string;
  kind: string;
  title: string;
  text: string;
  sql: string | null;
  chart: Chart | null;
  severity: "info" | "positive" | "warning";
}

export interface DatasetSummary {
  id: number;
  name: string;
  original_filename: string;
  table_name: string;
  status: string;
  row_count: number;
  column_count: number;
  created_at: string;
}

export interface DatasetDetail extends DatasetSummary {
  columns: Column[];
  profile: Profile | null;
  insights: { summary: string | null; items: Insight[] } | null;
}

export interface QueryLog {
  id: number;
  source: "nl" | "sql";
  question: string | null;
  sql: string | null;
  explanation: string | null;
  answer: string | null;
  status: "success" | "error" | "rejected" | "unanswerable";
  error: string | null;
  attempts: number;
  row_count: number;
  latency_ms: number;
  chart: Chart | null;
  feedback: number;
  created_at: string;
}

export interface QueryResult extends QueryLog {
  columns: string[];
  rows: unknown[][];
  truncated: boolean;
}

export interface RowsResult {
  columns: string[];
  rows: unknown[][];
  row_count: number;
  truncated: boolean;
}

export interface User {
  id: number;
  email: string;
}

export interface Health {
  status: string;
  database: boolean;
  llm: { provider: string; model: string; configured: boolean };
}

export interface Stats {
  total_queries: number;
  nl_queries: number;
  nl_success_rate: number | null;
  avg_attempts: number | null;
  avg_latency_ms: number | null;
  thumbs_up: number;
  thumbs_down: number;
}
