import { DailyPoint, formatTapNumber, localizeDigits, OKABE_ITO } from "./tapUtils";

/**
 * Hatching for days whose data is not complete: a non-colour cue on top of the lighter
 * sky-blue fill (echarts decal).
 */
export const INCOMPLETE_DECAL = {
    symbol: "rect",
    symbolSize: 1,
    dashArrayX: [1, 0],
    dashArrayY: [2, 4],
    rotation: -Math.PI / 4,
    color: "rgba(0, 0, 0, 0.55)",
};

export type DailyChartLabels = {
    litres: string;
    tokens: string;
    noData: string;
    incomplete: string;
};

/**
 * echarts options for the litres-per-day bar chart.
 * - Complete days: Okabe-Ito blue.
 * - Incomplete days: lighter sky blue with hatching, and a tooltip note.
 * - Days without data: no bar, and "no data" in the tooltip.
 */
export function buildDailyChartOption(points: DailyPoint[], labels: DailyChartLabels, language: string) {
    const axisLabels = points.map((p) => localizeDigits(p.date.slice(5), language)); // MM-DD

    const data = points.map((p) =>
        p.litres === null
            ? { value: null }
            : p.complete === false
            ? { value: p.litres, itemStyle: { color: OKABE_ITO.skyBlue, decal: INCOMPLETE_DECAL } }
            : { value: p.litres, itemStyle: { color: OKABE_ITO.blue } }
    );

    return {
        color: [OKABE_ITO.blue],
        grid: { left: "3%", right: "3%", top: 30, bottom: 10, containLabel: true },
        tooltip: {
            trigger: "axis",
            axisPointer: { type: "shadow" },
            formatter: (params: any) => {
                const index = Array.isArray(params) ? params[0]?.dataIndex : params?.dataIndex;
                const point = points[index];
                if (!point) {
                    return "";
                }
                const lines = [localizeDigits(point.date, language) + " (UTC)"];
                if (point.litres === null) {
                    lines.push(labels.noData);
                } else {
                    lines.push(labels.litres + ": " + formatTapNumber(point.litres, 0, language));
                    if (point.dispenses !== null) {
                        lines.push(labels.tokens + ": " + formatTapNumber(point.dispenses, 0, language));
                    }
                    if (point.complete === false) {
                        lines.push("▨ " + labels.incomplete);
                    }
                }
                return lines.join("<br/>");
            },
        },
        xAxis: {
            type: "category",
            data: axisLabels,
            axisLabel: { rotate: 45 },
        },
        yAxis: {
            type: "value",
            name: labels.litres,
            minInterval: 1,
            axisLabel: { formatter: (value: number) => localizeDigits(String(value), language) },
        },
        series: [
            {
                name: labels.litres,
                type: "bar",
                data,
                barMaxWidth: 24,
            },
        ],
    };
}
