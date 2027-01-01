/**
 * Pure helpers for the Taps page (docs/plan-mqtt-ingestion.md, phase 7).
 *
 * Accessibility: many users are red-green colourblind. Status is never shown by colour
 * alone (every status has its own text and icon), and all colours come from the
 * Okabe-Ito palette, never red against green.
 */
import { addDaysToDate } from "utils/utilsFunction/date-converter";
import { getCommaSeperateNumber } from "utils/utilsFunction/number-converter";

/** Okabe-Ito colours, plus white for text on blue. */
export const OKABE_ITO = {
    blue: "#0072B2",
    orange: "#E69F00",
    vermillion: "#D55E00",
    skyBlue: "#56B4E9",
    grey: "#999999",
    black: "#000000",
    white: "#FFFFFF",
};

/** Shown for a value the tap has not sent (yet). */
export const MISSING_VALUE = "—";

/**
 * Icon paths on a 24×24 view box (Material Design icons, Apache 2.0).
 * One distinct icon per status, so status can be told apart without colour.
 */
export const TAP_ICONS = {
    // check mark
    ok: "M9 16.17 4.83 12l-1.42 1.41L9 19 21 7l-1.41-1.41z",
    // triangle with an exclamation mark
    warning: "M1 21h22L12 2 1 21zm12-3h-2v-2h2v2zm0-4h-2v-4h2v4z",
    // crossed-out signal: nothing heard
    silent: "M21 1l-8.59 8.59L21 18.18V1zM4.77 4.5 3.5 5.77l6.36 6.36L1 21h17.73l2 2L22 21.73 4.77 4.5z",
    // a dash: not assigned to a scheme
    unassigned: "M19 13H5v-2h14v2z",
    // question mark: a status this page doesn't know
    unknown: "M11 18h2v-2h-2v2zm1-16C6.48 2 2 6.48 2 12s4.48 10 10 10 10-4.48 10-10S17.52 2 12 2zm0 18c-4.41 0-8-3.59-8-8s3.59-8 8-8 8 3.59 8 8-3.59 8-8 8zm0-14c-2.21 0-4 1.79-4 4h2c0-1.1.9-2 2-2s2 .9 2 2c0 2-3 1.75-3 5h2c0-2.25 3-2.5 3-5 0-2.21-1.79-4-4-4z",
    // water drop: measured by TokenTap
    tap: "M12 2c-5.33 4.55-8 8.48-8 11.8 0 4.98 3.8 8.2 8 8.2s8-3.22 8-8.2C20 10.48 17.33 6.55 12 2z",
};

export type TapIconName = keyof typeof TAP_ICONS;

export type TapStatusStyle = {
    /** i18n key in the "taps" namespace. */
    labelKey: string;
    icon: TapIconName;
    /** Fill of the chip or map marker. */
    background: string;
    /** Text and icon on that fill. */
    foreground: string;
};

export const TAP_STATUS_STYLES: { [status: string]: TapStatusStyle } = {
    ok: { labelKey: "status.ok", icon: "ok", background: OKABE_ITO.blue, foreground: OKABE_ITO.white },
    warning: { labelKey: "status.warning", icon: "warning", background: OKABE_ITO.orange, foreground: OKABE_ITO.black },
    silent: { labelKey: "status.silent", icon: "silent", background: OKABE_ITO.vermillion, foreground: OKABE_ITO.black },
    // Never sent for a scheme, but shown neutrally if it is.
    unassigned: { labelKey: "status.unassigned", icon: "unassigned", background: OKABE_ITO.grey, foreground: OKABE_ITO.black },
};

export const UNKNOWN_STATUS_STYLE: TapStatusStyle = {
    labelKey: "status.unknown",
    icon: "unknown",
    background: OKABE_ITO.grey,
    foreground: OKABE_ITO.black,
};

/** How a status chip or marker looks; a status this page doesn't know is neutral grey. */
export function tapStatusStyle(status: string | null | undefined): TapStatusStyle {
    return (status && TAP_STATUS_STYLES[status]) || UNKNOWN_STATUS_STYLE;
}

/** i18n keys of alert kinds; unknown kinds show the server's English label. */
export const ALERT_KIND_KEYS: { [kind: string]: string } = {
    low_battery: "alertKind.low_battery",
    not_charging: "alertKind.not_charging",
    silent: "alertKind.silent",
    moved: "alertKind.moved",
};

/**
 * HTML of a map marker: a round pin in the status colours with the status icon.
 * Built only from the constants above, so it is safe to pass to Leaflet's divIcon.
 */
export function tapMarkerHtml(status: string | null | undefined, selected: boolean): string {
    const style = tapStatusStyle(status);
    return (
        `<span class="tap-marker__pin${selected ? " tap-marker__pin--selected" : ""}"` +
        ` style="background:${style.background};color:${style.foreground}">` +
        `<svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true" focusable="false">` +
        `<path fill="currentColor" d="${TAP_ICONS[style.icon]}"/></svg></span>`
    );
}

// ---------------------------------------------------------------------------
// Numbers and digits

const DEVANAGARI_DIGITS = ["०", "१", "२", "३", "४", "५", "६", "७", "८", "९"];

/**
 * Devanagari digits in the Nepali UI ("nep"), as getNumberByLanguage does; other characters
 * stay as they are.
 */
export function localizeDigits(text: string, language: string): string {
    if (language !== "nep") {
        return text;
    }
    return text.replace(/[0-9]/g, (digit) => DEVANAGARI_DIGITS[+digit]);
}

/**
 * A number with a fixed number of decimals and the panel's thousands separators
 * (e.g. 1,23,456.5), in the UI language's digits. Null when there is no value.
 */
export function formatTapNumber(value: number | string | null | undefined, decimals: number, language: string): string | null {
    if (value === null || value === undefined || value === "") {
        return null;
    }
    const number = Number(value);
    if (!isFinite(number)) {
        return null;
    }
    return localizeDigits(getCommaSeperateNumber(number.toFixed(decimals)), language);
}

// ---------------------------------------------------------------------------
// Time

const pad = (value: number) => (value < 10 ? "0" + value : "" + value);

/** "2026-12-30 08:15 UTC" in the UI language's digits; "" for a missing or bad time. */
export function formatUtcDateTime(iso: string | null | undefined, language: string): string {
    if (!iso) {
        return "";
    }
    const date = new Date(iso);
    if (isNaN(date.getTime())) {
        return "";
    }
    const text =
        date.getUTCFullYear() + "-" + pad(date.getUTCMonth() + 1) + "-" + pad(date.getUTCDate()) +
        " " + pad(date.getUTCHours()) + ":" + pad(date.getUTCMinutes());
    return localizeDigits(text, language) + " UTC";
}

export type LastSeen =
    | { kind: "never" }
    | { kind: "justNow" }
    | { kind: "minutes"; value: number }
    | { kind: "hours"; value: number }
    | { kind: "days"; value: number }
    /** More than a week ago: show the UTC date-time. */
    | { kind: "at"; iso: string };

/** How long ago a tap was last heard from, relative to now (no time zone involved). */
export function lastSeen(at: string | null | undefined, now: Date): LastSeen {
    if (!at) {
        return { kind: "never" };
    }
    const time = new Date(at).getTime();
    if (isNaN(time)) {
        return { kind: "never" };
    }
    const minutes = Math.floor((now.getTime() - time) / 60000);
    if (minutes < 1) {
        return { kind: "justNow" }; // also a clock that is a little ahead
    }
    if (minutes < 60) {
        return { kind: "minutes", value: minutes };
    }
    if (minutes < 24 * 60) {
        return { kind: "hours", value: Math.floor(minutes / 60) };
    }
    if (minutes < 7 * 24 * 60) {
        return { kind: "days", value: Math.floor(minutes / (24 * 60)) };
    }
    return { kind: "at", iso: at };
}

/**
 * The part of i18next's t() that formatLastSeen uses: a key, or a key with the {{n}} value.
 * Written as two argument lists because i18next's TFunction (its overloads) doesn't fit a single
 * signature with an optional second argument.
 */
type TranslateLastSeen = (...args: [key: string] | [key: string, options: { n: string }]) => string;

/** Translates a LastSeen with the "taps" namespace's lastSeen.* keys. */
export function formatLastSeen(seen: LastSeen, t: TranslateLastSeen, language: string): string {
    switch (seen.kind) {
        case "never":
            return t("taps:lastSeen.never");
        case "justNow":
            return t("taps:lastSeen.justNow");
        case "minutes":
            return t("taps:lastSeen.minutes", { n: localizeDigits(String(seen.value), language) });
        case "hours":
            return t("taps:lastSeen.hours", { n: localizeDigits(String(seen.value), language) });
        case "days":
            return t(seen.value === 1 ? "taps:lastSeen.day" : "taps:lastSeen.days", {
                n: localizeDigits(String(seen.value), language),
            });
        default:
            return formatUtcDateTime(seen.iso, language);
    }
}

// ---------------------------------------------------------------------------
// Daily litres

export type DailyRow = {
    date: string;
    litres: number | string | null;
    dispenses?: number | null;
    complete?: boolean | null;
};

export type DailyPoint = {
    /** 'YYYY-MM-DD', a UTC day. */
    date: string;
    /** Null on a day without data. */
    litres: number | null;
    dispenses: number | null;
    /** Null on a day without data. */
    complete: boolean | null;
};

/** Number of days in the detail chart. */
export const CHART_DAYS = 30;

/** First and last UTC day of the chart that ends on the given UTC day ('YYYY-MM-DD'). */
export function chartRange(today: string, days: number = CHART_DAYS) {
    return { dateFrom: addDaysToDate(today, -(days - 1)), dateTo: today };
}

/**
 * One point per UTC day, oldest first, ending on `today`: the API leaves out days without
 * data, which become empty points. Rows outside the range are ignored.
 * @param today the last day, 'YYYY-MM-DD' (getTodayUTC(); never the browser's day)
 */
export function fillDailySeries(rows: DailyRow[] | null | undefined, today: string, days: number = CHART_DAYS): DailyPoint[] {
    const byDate: { [date: string]: DailyRow } = {};
    (Array.isArray(rows) ? rows : []).forEach((row) => {
        if (row && row.date) {
            byDate[row.date] = row;
        }
    });

    const { dateFrom } = chartRange(today, days);
    const points: DailyPoint[] = [];
    for (let i = 0; i < days; i++) {
        const date = addDaysToDate(dateFrom, i);
        const row = byDate[date];
        const litres = row && row.litres !== null && row.litres !== "" ? Number(row.litres) : NaN;
        points.push(
            row && isFinite(litres)
                ? {
                      date,
                      litres,
                      dispenses: row.dispenses === undefined ? null : row.dispenses,
                      complete: row.complete !== false,
                  }
                : { date, litres: null, dispenses: null, complete: null }
        );
    }
    return points;
}

// ---------------------------------------------------------------------------
// Map

export type LatLon = [number, number];

/** A latitude/longitude pair, or null when either is missing or out of range. */
export function toLatLon(lat: unknown, lon: unknown): LatLon | null {
    if (lat === null || lat === undefined || lat === "" || lon === null || lon === undefined || lon === "") {
        return null;
    }
    const latitude = Number(lat);
    const longitude = Number(lon);
    if (!isFinite(latitude) || !isFinite(longitude) || Math.abs(latitude) > 90 || Math.abs(longitude) > 180) {
        return null;
    }
    // 0,0 is in the ocean: a tap or scheme without a fix, not a real place.
    if (latitude === 0 && longitude === 0) {
        return null;
    }
    return [latitude, longitude];
}
