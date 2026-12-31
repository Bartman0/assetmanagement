// Known problems of the current code (step 0 of docs/plan-react-upgrade.md), allowed in the page
// smoke tests so that only NEW errors fail them. One entry per problem, with the reason.
// Fix a problem and remove its entry; the test prints the entries that matched nothing.
// The browser smoke run has the same list for the browser: e2e/tests/known-problems.ts.

export interface KnownProblem {
  id: string;
  /** Route paths from routes.ts (e.g. "/auth/home", "/scheme/:scheme/home"), or "*" for all. */
  routes: string[] | "*";
  langs?: string[];
  /** Matched against the console.error text (arguments formatted into the message). */
  match: RegExp;
  reason: string;
}

const missingKey = (component: string) =>
  new RegExp(`unique "key" prop[\\s\\S]*render method of \`${component}\``);

export const KNOWN_PROBLEMS: KnownProblem[] = [
  {
    id: "sidebar-missing-key",
    routes: "*",
    match: missingKey("Sidebar"),
    reason: "Sidebar.tsx renders the sub-menu links inside UncontrolledCollapse without a key (every page with the menu).",
  },
  {
    id: "home-tariff-missing-key",
    routes: ["/scheme/:scheme/home", "/auth/home"],
    match: missingKey("Tariff"),
    reason: "The tariff card on both home pages (Public/Home/Tariff.tsx) renders a list without keys.",
  },
  {
    id: "home-maintenance-tr-in-table",
    routes: ["/scheme/:scheme/home"],
    match: /validateDOMNesting[\s\S]*<tr>[\s\S]*MaintainanceCostChart/,
    reason: "MaintainanceCostChart.tsx puts <tr> directly in <table> without <tbody>.",
  },
  {
    id: "cost-visualization-datatable-missing-key",
    routes: ["/scheme/:scheme/cost-visualization"],
    match: missingKey("DataTable"),
    reason: "The table under the maintenance cost doughnut charts (CostVisualization DataTable) renders rows without keys.",
  },
  {
    id: "asset-table-missing-key",
    routes: ["/scheme/:scheme/asset-components", "/auth/asset-components"],
    match: missingKey("AssetTable"),
    reason: "AssetTable renders its rows without keys (public and configuration asset components).",
  },
  {
    id: "tariff-form-missing-key",
    routes: ["/auth/tarrif-rates"],
    match: missingKey("FieldArrayInner"),
    reason: "The use-based tariff form (UseBased/Form.tsx) renders its FieldArray rows without keys.",
  },
  {
    id: "quality-results-select-value-array",
    routes: ["/scheme/:scheme/quality-test-results"],
    match: /Invalid prop `value` of type `array` supplied to `StyledSelect`, expected `object`/,
    reason: "The quality test result charts pass an array as value to the single StyledSelect (propTypes says object).",
  },
  {
    id: "water-test-form-null-value",
    routes: ["/auth/water-quality-test"],
    match: /`value` prop on `input` should not be null/,
    reason: "The water test result form (ManageWaterTestResult/Form.tsx) gives a parameter input value null.",
  },
  {
    id: "supply-record-value-and-default-value",
    routes: ["/auth/water-supply-record"],
    match: /contains an input of type \w+ with both value and defaultValue props/,
    reason: "The water supply record form sets both value and defaultValue on the total supply input.",
  },
];

export function findKnownProblem(route: string, lang: string, message: string): KnownProblem | undefined {
  return KNOWN_PROBLEMS.find(
    (p) =>
      (p.routes === "*" || p.routes.includes(route)) &&
      (!p.langs || p.langs.includes(lang)) &&
      p.match.test(message)
  );
}
