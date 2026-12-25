import type { Key } from "./home";

// Eleven pictograms on one 32 px grid: flat, filled, no perspective. Paths use the even-odd rule.
const sheet = "M5 2h15l7 7v21H5z";

export const tools: { name: string; copy: Key; path: string }[] = [
  { name: "local_summarize", copy: "t_sum", path: `${sheet}M9 12h14v3H9zM9 18h8v3H9z` },
  { name: "local_classify", copy: "t_cls", path: "M2 7h18l10 9-10 9H2zM7 13v6h6v-6z" },
  { name: "local_extract", copy: "t_ext", path: "M2 2h20v8H12v12h10v8H2zM15 13h9V9l7 7-7 7v-4h-9z" },
  { name: "local_boilerplate", copy: "t_boil", path: "M2 2h18v4H6v18H2zM9 9h21v21H9zM13 15h13v3H13zM13 21h13v3H13z" },
  { name: "local_commit_msg", copy: "t_commit", path: "M1 14h6.3a9 9 0 0 1 17.4 0H31v4h-6.3a9 9 0 0 1-17.4 0H1zM12 12v8h8v-8z" },
  { name: "local_lint_summary", copy: "t_lint", path: "M2 4h5v5H2zM10 4h20v5H10zM2 13h5v5H2zM10 13h20v5H10zM2 23h5v5H2zM10 23h9v5h-9z" },
  { name: "local_translate", copy: "t_tr", path: "M2 8h18V2l10 9H2zM30 24H12v6L2 21h28z" },
  { name: "local_explain_code", copy: "t_expl", path: "M11 5v7l-5 4 5 4v7L1 18v-4zM21 5v7l5 4-5 4v7l10-9v-4zM14 13h4v6h-4z" },
  { name: "local_describe_image", copy: "t_img", path: "M2 4h28v24H2zM6 24h20l-7-10-5 6-3-3zM7 8v4h4V8z" },
  { name: "local_delegate", copy: "t_gen", path: "M2 3h16v13h6l-8 9-8-9h6V7H2zM2 27h28v3H2z" },
  { name: "local_status", copy: "t_status", path: "M3 20h6v9H3zM13 12h6v17h-6zM23 3h6v26h-6z" },
];
