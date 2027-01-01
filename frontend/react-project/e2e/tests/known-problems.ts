// Known problems of the current code (step 0 of docs/plan-react-upgrade.md), allowed in the
// browser smoke run so that only NEW errors fail it. One entry per problem, with the reason.
// Fix a problem and remove its entry; the run lists entries that matched nothing.
//
// Every console.error and uncaught exception must match an entry here; anything else fails
// the test of the page it happened on.

import type { Lang } from './pages';

export interface KnownProblem {
    id: string;
    /** Page ids (see pages.ts, plus the ui-* interaction ids), or '*' for every page. */
    pages: string[] | '*';
    langs?: Lang[];
    /** Matched against the console text or the exception message. */
    match: RegExp;
    reason: string;
}

// React warnings look like 'Warning: Each child in a list should have a unique "key" prop.%s%s ...
// Check the render method of `Sidebar`.' (the console text keeps the %s placeholders and appends
// the arguments), so the component name is part of the match.
const missingKey = (component: string) => new RegExp(`unique "key" prop[\\s\\S]*render method of \`${component}\``);

export const KNOWN_PROBLEMS: KnownProblem[] = [
    {
        id: 'sidebar-missing-key',
        pages: '*',
        match: missingKey('Sidebar'),
        reason: 'Sidebar.tsx renders the sub-menu links inside UncontrolledCollapse without a key (every page with the menu).',
    },
    {
        id: 'home-tariff-missing-key',
        pages: ['public-home', 'auth-home'],
        match: missingKey('Tariff'),
        reason: 'The tariff card on both home pages (Public/Home/Tariff.tsx) renders a list without keys.',
    },
    {
        id: 'home-maintenance-tr-in-table',
        pages: ['public-home'],
        match: /validateDOMNesting[\s\S]*<tr>[\s\S]*MaintainanceCostChart/,
        reason: 'MaintainanceCostChart.tsx puts <tr> directly in <table> without <tbody>.',
    },
    {
        id: 'cost-visualization-datatable-missing-key',
        pages: ['public-cost-visualization'],
        match: missingKey('DataTable'),
        reason: 'The table under the maintenance cost doughnut charts (CostVisualization DataTable) renders rows without keys.',
    },
    {
        id: 'asset-table-missing-key',
        pages: ['public-asset-components', 'auth-asset-components'],
        match: missingKey('AssetTable'),
        reason: 'AssetTable renders its rows without keys (public and configuration asset components).',
    },
    {
        id: 'tariff-form-missing-key',
        pages: ['auth-tarrif-rates'],
        match: missingKey('FieldArrayInner'),
        reason: 'The use-based tariff form (UseBased/Form.tsx) renders its FieldArray rows without keys.',
    },
    {
        id: 'quality-results-select-value-array',
        pages: ['public-quality-test-results', 'ui-select'],
        match: /Invalid prop `value` of type `array` supplied to `StyledSelect`, expected `object`/,
        reason: 'The quality test result charts pass an array as value to the single StyledSelect (propTypes says object).',
    },
    {
        id: 'water-test-form-null-value',
        pages: ['auth-water-quality-test'],
        match: /`value` prop on `%s` should not be null[\s\S]*FieldArrayInner/,
        reason: 'The water test result form (ManageWaterTestResult/Form.tsx) gives a parameter input value null.',
    },
    {
        id: 'supply-record-value-and-default-value',
        pages: ['auth-water-supply-record'],
        match: /contains an input of type %s with both value and defaultValue props/,
        reason: 'The water supply record form sets both value and defaultValue on the total supply input.',
    },
    {
        id: 'general-info-modal-null-value',
        pages: ['ui-modal'],
        match: /`value` prop on `%s` should not be null[\s\S]*GeneralInfo/,
        reason: 'The general information edit modal (Protected/Home/GeneralInfo) passes null to the longitude/latitude inputs when the scheme has none.',
    },
    // New with React 18.3 (step 2): deprecation warnings for existing code, not new defects.

    {
        id: 'styled-select-default-props',
        pages: '*',
        match: /Support for defaultProps will be removed from function components[^\n]*\n\s*at StyledSelect /,
        reason: 'React 18.3 deprecates defaultProps on function components; StyledSelect.tsx and CreatableSelect.tsx (both functions named StyledSelect) use them. Move them to default parameters by step 6 (React 19 ignores them).',
    },
    // New with reactstrap 9 (step 5).
    {
        id: 'reactstrap-tooltip-transition',
        pages: '*',
        match: /The prop `(transition\.timeout` is marked as required in `PopperContent|timeout` is marked as required in `Fade)`/,
        reason: "reactstrap 9.2.3 bug: PopperContent copies Fade.defaultProps, which Fade (now a function component) no longer has, and Tooltip can't pass a transition (warned by PopperContent, and by Fade when the tooltip opens). Only effect: tooltips show without their fade. React 19 (step 6) no longer checks propTypes.",
    },

];

/** Problems outside the browser console, checked by the run itself. */
export const KNOWN_BACKEND_PROBLEMS = {
    superuserWebLogin:
        'The superuser (contract_super) has no water scheme; POST /api/v1/web-login/ answers 500 ' +
        '(WebUserLoginSerializer reads user.water_scheme.scheme_name), so the panel only works for users of a scheme.',
};

export function findKnownProblem(pageId: string, lang: Lang, message: string): KnownProblem | undefined {
    return KNOWN_PROBLEMS.find(
        (p) =>
            (p.pages === '*' || p.pages.includes(pageId)) &&
            (!p.langs || p.langs.includes(lang)) &&
            p.match.test(message),
    );
}
