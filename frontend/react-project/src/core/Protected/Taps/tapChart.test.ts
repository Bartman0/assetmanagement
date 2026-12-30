import { buildDailyChartOption, INCOMPLETE_DECAL } from "./tapChart";
import { fillDailySeries } from "./tapUtils";

const labels = { litres: "Litres", tokens: "Tokens", noData: "No data", incomplete: "Data for this day is not complete" };

describe("buildDailyChartOption", () => {
    const points = fillDailySeries(
        [
            { date: "2026-12-28", litres: 100, dispenses: 5, complete: true },
            { date: "2026-12-30", litres: 40, dispenses: 2, complete: false },
        ],
        "2026-12-30",
        3
    );

    it("hatches incomplete days and leaves days without data empty, in Okabe-Ito colours", () => {
        const option = buildDailyChartOption(points, labels, "en");
        const data: any[] = option.series[0].data;
        expect(data[0]).toEqual({ value: 100, itemStyle: { color: "#0072B2" } });
        expect(data[1]).toEqual({ value: null });
        expect(data[2].itemStyle.color).toBe("#56B4E9");
        expect(data[2].itemStyle.decal).toBe(INCOMPLETE_DECAL);
        expect(option.xAxis.data).toEqual(["12-28", "12-29", "12-30"]);
    });

    it("explains incomplete and empty days in the tooltip, with Nepali digits in the Nepali UI", () => {
        const option = buildDailyChartOption(points, labels, "nep");
        const formatter = option.tooltip.formatter;
        expect(formatter([{ dataIndex: 2 }])).toContain("Data for this day is not complete");
        expect(formatter([{ dataIndex: 2 }])).toContain("४०");
        expect(formatter([{ dataIndex: 1 }])).toContain("No data");
        expect(formatter([{ dataIndex: 0 }])).not.toContain("not complete");
        expect(option.xAxis.data[0]).toBe("१२-२८");
    });
});
