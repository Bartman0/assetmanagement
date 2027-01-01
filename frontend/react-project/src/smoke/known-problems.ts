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

// React 18.3 warns once per component that defaultProps on function components will stop working
// (React 19 ignores them). The first line of the component stack names the component and its file,
// so the match can tell a library's components from the app's.
const defaultPropsIn = (where: string) =>
  new RegExp(`Support for defaultProps will be removed from function components[^\\n]*\\n\\s*at \\S+ \\([^)\\n]*${where}`);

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
  // New with React 18.3 (step 2): deprecation warnings for existing code, not new defects.
  {
    id: "reactstrap-default-props",
    routes: "*",
    match: defaultPropsIn("reactstrap"),
    reason: "React 18.3 deprecates defaultProps on function components; reactstrap 8 uses them (Nav, NavItem, Row, Col, Table, TabPane, Tooltip, ...). Goes with reactstrap 9 (step 5).",
  },
  {
    id: "lightbox-default-props",
    routes: "*",
    match: defaultPropsIn("simple-react-lightbox"),
    reason: "React 18.3 deprecates defaultProps on function components; simple-react-lightbox uses them. Goes when it is replaced (step 4).",
  },
  {
    id: "styled-select-default-props",
    routes: "*",
    match: /Support for defaultProps will be removed from function components[^\n]*\n\s*at StyledSelect /,
    reason: "React 18.3 deprecates defaultProps on function components; StyledSelect.tsx and CreatableSelect.tsx (both functions named StyledSelect) use them. Move them to default parameters by step 6 (React 19 ignores them); careful, propTypes marks options as required and the default [] hides undefined options today.",
  },
  {
    id: "helmet-unsafe-lifecycle",
    routes: "*",
    match: /UNSAFE_componentWillMount in strict mode[\s\S]*SideEffect\(NullComponent\)/,
    reason: "StrictMode (on since step 2) warns about UNSAFE_componentWillMount in react-side-effect, which react-helmet 6 uses for the <Helmet> title in App.tsx. Goes with react-helmet-async (step 4).",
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
