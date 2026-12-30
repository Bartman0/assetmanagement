import {
    fillDailySeries,
    formatLastSeen,
    formatTapNumber,
    formatUtcDateTime,
    lastSeen,
    localizeDigits,
    OKABE_ITO,
    TAP_ICONS,
    TAP_STATUS_STYLES,
    tapMarkerHtml,
    tapStatusStyle,
    toLatLon,
    UNKNOWN_STATUS_STYLE,
} from "./tapUtils";

const OKABE_ITO_FILLS = ["#0072B2", "#E69F00", "#D55E00", "#56B4E9", "#999999", "#000000"];
const TEXT_COLOURS = ["#000000", "#FFFFFF"];

describe("tap status styles", () => {
    const statuses = ["ok", "warning", "silent", "unassigned"];

    it("has a style for every status the server sends", () => {
        statuses.forEach((status) => expect(TAP_STATUS_STYLES[status]).toBeDefined());
    });

    it("uses only Okabe-Ito colours, with black or white text", () => {
        [...statuses.map((s) => tapStatusStyle(s)), UNKNOWN_STATUS_STYLE].forEach((style) => {
            expect(OKABE_ITO_FILLS).toContain(style.background);
            expect(TEXT_COLOURS).toContain(style.foreground);
        });
    });

    it("gives every status its own label and its own icon, so colour is never the only cue", () => {
        const styles = [...statuses.map((s) => tapStatusStyle(s)), UNKNOWN_STATUS_STYLE];
        const icons = styles.map((s) => s.icon);
        const paths = icons.map((icon) => TAP_ICONS[icon]);
        const labels = styles.map((s) => s.labelKey);
        expect(new Set(icons).size).toBe(styles.length);
        expect(new Set(paths).size).toBe(styles.length);
        expect(new Set(labels).size).toBe(styles.length);
        paths.forEach((path) => expect(path).toBeTruthy());
    });

    it("maps ok, warning and silent to blue, orange and vermillion, and unassigned to neutral grey", () => {
        expect(tapStatusStyle("ok").background).toBe(OKABE_ITO.blue);
        expect(tapStatusStyle("warning").background).toBe(OKABE_ITO.orange);
        expect(tapStatusStyle("silent").background).toBe(OKABE_ITO.vermillion);
        expect(tapStatusStyle("unassigned").background).toBe(OKABE_ITO.grey);
    });

    it("shows an unknown or missing status as neutral grey with a question mark", () => {
        expect(tapStatusStyle("broken")).toBe(UNKNOWN_STATUS_STYLE);
        expect(tapStatusStyle(null)).toBe(UNKNOWN_STATUS_STYLE);
        expect(tapStatusStyle(undefined).icon).toBe("unknown");
    });

    it("builds a marker in the status colours with the status icon", () => {
        const html = tapMarkerHtml("warning", true);
        expect(html).toContain("background:#E69F00");
        expect(html).toContain(TAP_ICONS.warning);
        expect(html).toContain("tap-marker__pin--selected");
        expect(tapMarkerHtml("ok", false)).not.toContain("--selected");
    });
});

describe("fillDailySeries", () => {
    it("gives 30 UTC days ending today, oldest first, with empty days filled in", () => {
        const points = fillDailySeries(
            [
                { date: "2026-12-01", litres: 120, dispenses: 6, complete: true },
                { date: "2026-12-29", litres: 80.5, dispenses: 4, complete: false },
                { date: "2026-12-30", litres: "20", dispenses: 1, complete: false },
            ],
            "2026-12-30"
        );
        expect(points).toHaveLength(30);
        expect(points[0].date).toBe("2026-12-01");
        expect(points[29].date).toBe("2026-12-30");
        expect(points[0]).toEqual({ date: "2026-12-01", litres: 120, dispenses: 6, complete: true });
        expect(points[1]).toEqual({ date: "2026-12-02", litres: null, dispenses: null, complete: null });
        expect(points[28]).toEqual({ date: "2026-12-29", litres: 80.5, dispenses: 4, complete: false });
        expect(points[29].litres).toBe(20);
        expect(points.filter((p) => p.litres === null)).toHaveLength(27);
    });

    it("crosses month and year ends in UTC, and ignores rows outside the range", () => {
        const points = fillDailySeries(
            [
                { date: "2026-12-31", litres: 1, complete: true },
                { date: "2027-01-02", litres: 5, complete: true },
                { date: "2027-01-05", litres: 9, complete: true },
            ],
            "2027-01-03",
            5
        );
        expect(points.map((p) => p.date)).toEqual(["2026-12-30", "2026-12-31", "2027-01-01", "2027-01-02", "2027-01-03"]);
        expect(points.map((p) => p.litres)).toEqual([null, 1, null, 5, null]);
    });

    it("gives only empty days for no data or an error body", () => {
        expect(fillDailySeries([], "2026-03-01").every((p) => p.litres === null)).toBe(true);
        expect(fillDailySeries(null, "2026-03-01")).toHaveLength(30);
        expect(fillDailySeries({ detail: "Not found." } as any, "2026-03-01")).toHaveLength(30);
        // 2024 is a leap year
        expect(fillDailySeries([], "2024-03-01", 2).map((p) => p.date)).toEqual(["2024-02-29", "2024-03-01"]);
    });
});

describe("lastSeen", () => {
    const now = new Date("2026-12-30T12:00:00Z");

    it("is relative for the last week, then the UTC date-time", () => {
        expect(lastSeen(null, now)).toEqual({ kind: "never" });
        expect(lastSeen("not a date", now)).toEqual({ kind: "never" });
        expect(lastSeen("2026-12-30T11:59:30Z", now)).toEqual({ kind: "justNow" });
        // a tap clock a little ahead
        expect(lastSeen("2026-12-30T12:01:00Z", now)).toEqual({ kind: "justNow" });
        expect(lastSeen("2026-12-30T11:48:00Z", now)).toEqual({ kind: "minutes", value: 12 });
        expect(lastSeen("2026-12-30T11:00:00Z", now)).toEqual({ kind: "hours", value: 1 });
        expect(lastSeen("2026-12-29T12:00:01Z", now)).toEqual({ kind: "hours", value: 23 });
        // an offset is just another way of writing the same moment: 06:45 UTC, 29 h 15 min ago
        expect(lastSeen("2026-12-29T12:30:00+05:45", now)).toEqual({ kind: "days", value: 1 });
        expect(lastSeen("2026-12-23T12:00:01Z", now)).toEqual({ kind: "days", value: 6 });
        expect(lastSeen("2026-12-23T12:00:00Z", now)).toEqual({ kind: "at", iso: "2026-12-23T12:00:00Z" });
    });

    it("formats in English and in Nepali with Devanagari digits", () => {
        const t = (key: string, options?: any) => key + (options && options.n !== undefined ? "|" + options.n : "");
        expect(formatLastSeen({ kind: "minutes", value: 12 }, t, "en")).toBe("taps:lastSeen.minutes|12");
        expect(formatLastSeen({ kind: "minutes", value: 12 }, t, "nep")).toBe("taps:lastSeen.minutes|१२");
        expect(formatLastSeen({ kind: "days", value: 1 }, t, "en")).toBe("taps:lastSeen.day|1");
        expect(formatLastSeen({ kind: "days", value: 3 }, t, "en")).toBe("taps:lastSeen.days|3");
        expect(formatLastSeen({ kind: "never" }, t, "en")).toBe("taps:lastSeen.never");
        expect(formatLastSeen({ kind: "at", iso: "2026-12-20T08:05:00Z" }, t, "en")).toBe("2026-12-20 08:05 UTC");
        expect(formatLastSeen({ kind: "at", iso: "2026-12-20T08:05:00Z" }, t, "nep")).toBe("२०२६-१२-२० ०८:०५ UTC");
    });

    it("gives the UTC date-time whatever the offset in the string", () => {
        expect(formatUtcDateTime("2026-12-31T02:30:00+05:45", "en")).toBe("2026-12-30 20:45 UTC");
        expect(formatUtcDateTime(null, "en")).toBe("");
        expect(formatUtcDateTime("garbage", "en")).toBe("");
    });
});

describe("numbers", () => {
    it("uses Devanagari digits in the Nepali UI only", () => {
        expect(localizeDigits("12.60 -71", "nep")).toBe("१२.६० -७१");
        expect(localizeDigits("12.60", "en")).toBe("12.60");
    });

    it("formats values with fixed decimals and leaves missing values out", () => {
        expect(formatTapNumber(12.6, 2, "en")).toBe("12.60");
        expect(formatTapNumber(-71, 0, "en")).toBe("-71");
        expect(formatTapNumber(123456.4, 0, "en")).toBe("1,23,456");
        expect(formatTapNumber(1234, 0, "nep")).toBe("१,२३४");
        expect(formatTapNumber(0, 0, "en")).toBe("0");
        expect(formatTapNumber(null, 0, "en")).toBeNull();
        expect(formatTapNumber(undefined, 0, "en")).toBeNull();
        expect(formatTapNumber("x", 0, "en")).toBeNull();
    });
});

describe("toLatLon", () => {
    it("accepts valid positions only", () => {
        expect(toLatLon(27.7, 85.3)).toEqual([27.7, 85.3]);
        expect(toLatLon("27.7", "85.3")).toEqual([27.7, 85.3]);
        expect(toLatLon(null, 85.3)).toBeNull();
        expect(toLatLon("", "")).toBeNull();
        expect(toLatLon(0, 0)).toBeNull();
        expect(toLatLon(91, 10)).toBeNull();
        expect(toLatLon("abc", 10)).toBeNull();
    });
});
