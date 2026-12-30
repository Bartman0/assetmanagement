const DATE_ONLY = /^(\d{4})-(\d{2})-(\d{2})$/;

const pad = (value: number) => (value < 10 ? "0" + value : "" + value);

/**
 * Formats a date as a Gregorian 'YYYY-MM-DD' calendar day.
 * - A Date object is a day picked in a date picker (local midnight of that day),
 *   so it is read with local getters: the day the user picked, no time-zone shift.
 * - A 'YYYY-MM-DD' string is already a calendar day and is returned as it is.
 * - Any other string is a moment (e.g. ISO 8601 with time); it gives its UTC date.
 */
export default function formatDate(date?: string | Date | null) {
  if (!date) {
    return "";
  }

  if (date instanceof Date) {
    if (isNaN(date.getTime())) {
      return "";
    }
    return date.getFullYear() + "-" + pad(date.getMonth() + 1) + "-" + pad(date.getDate());
  }

  const trimmed = date.trim();
  if (DATE_ONLY.test(trimmed)) {
    return trimmed;
  }

  const moment = new Date(trimmed);
  if (isNaN(moment.getTime())) {
    return "";
  }
  return moment.toISOString().slice(0, 10);
}

/**
 * Turns a 'YYYY-MM-DD' calendar day into a local Date at midnight of that day,
 * for showing it in a date picker. new Date('YYYY-MM-DD') would be UTC midnight,
 * which shows the previous day west of UTC.
 * Other values are passed to new Date() as they are.
 */
export const parseDate = (value?: string | Date | null): Date | null => {
  if (!value) {
    return null;
  }
  if (value instanceof Date) {
    return isNaN(value.getTime()) ? null : value;
  }
  const match = DATE_ONLY.exec(value.trim());
  const date = match ? new Date(+match[1], +match[2] - 1, +match[3]) : new Date(value);
  return isNaN(date.getTime()) ? null : date;
}

/**
 * Adds a number of days to a 'YYYY-MM-DD' calendar day and returns 'YYYY-MM-DD'.
 * Calendar arithmetic in UTC, so no time-zone or daylight-saving shift.
 */
export const addDaysToDate = (date: string, days: number) => {
  const match = DATE_ONLY.exec((date || "").trim());
  if (!match) {
    return "";
  }
  const utc = new Date(Date.UTC(+match[1], +match[2] - 1, +match[3] + days));
  return utc.toISOString().slice(0, 10);
}

/** Today's date in UTC, as 'YYYY-MM-DD'. */
export const getTodayUTC = () => new Date().toISOString().slice(0, 10);


export const getWeekDay = (string) => {
  return new Date(string).toLocaleString('en-us', { weekday: 'long' })?.substring(0, 3)?.toUpperCase()
}

export const getYearFromDate = (date) => {
  if (date) {
    const split = date.split("-")
    if (split) {
      return split[0]
    }
    return ""
  }
  return ""
}


/** Default date for forms and API calls: today's UTC date, 'YYYY-MM-DD'. */
export const getDefaultDate = () => getTodayUTC()
