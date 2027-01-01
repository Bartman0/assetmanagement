import React from 'react';
import { fireEvent, render, screen } from '@testing-library/react';

import EnglishDatePicker from './EnglishDatepicker';
import formatDate, { getTodayUTC } from 'utils/utilsFunction/date-converter';

// Dates are calendar days ('YYYY-MM-DD'). The picker works in the browser's time zone, and the
// app converts with formatDate/parseDate, so a picked day must stay that day in every time zone,
// also when it is already the next (or still the previous) day in UTC.
// Zone, and its local day of the month at the fixed "now" below.
const ZONES: [string, number][] = [
    ['UTC', 30],
    ['America/Los_Angeles', 30],
    ['Asia/Kathmandu', 1],
    ['Pacific/Kiritimati', 1],
    ['Pacific/Pago_Pago', 30],
];
const originalTZ = process.env.TZ;

beforeEach(() => {
    // 23:30 UTC: the next day in Kathmandu and Kiritimati, the same day further west.
    vi.useFakeTimers({ toFake: ['Date'] });
    vi.setSystemTime(new Date('2025-09-30T23:30:00Z'));
});

afterEach(() => {
    vi.useRealTimers();
    process.env.TZ = originalTZ;
});

describe.each(ZONES)('in %s', (zone, localDay) => {
    beforeEach(() => {
        // Node applies a new TZ at once.
        process.env.TZ = zone;
    });

    test('runs in that time zone', () => {
        expect(new Date().getDate()).toBe(localDay);
    });

    test('shows the given day', () => {
        render(<EnglishDatePicker name="d" value="2025-09-30" handleChange={() => undefined} />);

        expect((screen.getByRole('textbox') as HTMLInputElement).value).toBe('2025-09-30');
    });

    test('a picked day is that day for the API', () => {
        const handleChange = vi.fn();
        render(<EnglishDatePicker name="d" value="2025-09-30" handleChange={handleChange} />);

        fireEvent.click(screen.getByRole('textbox'));
        fireEvent.click(document.querySelector('.react-datepicker__day--015:not(.react-datepicker__day--outside-month)')!);

        expect(handleChange).toHaveBeenCalledTimes(1);
        expect(formatDate(handleChange.mock.calls[0][0])).toBe('2025-09-15');
    });

    test('today is the UTC date', () => {
        expect(getTodayUTC()).toBe('2025-09-30');
    });
});
