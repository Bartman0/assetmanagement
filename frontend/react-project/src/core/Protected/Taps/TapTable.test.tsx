import React from "react";
import { act, render, screen, fireEvent } from "@testing-library/react";
import i18n from "i18n/i18n";
import TapTable from "./TapTable";
import { TapDevice } from "store/modules/telemetry/getTapDevices";

const device = (overrides: Partial<TapDevice>): TapDevice => ({
    device_id: "11111111-1111-1111-1111-111111111111",
    name: "Tap 1",
    label: "",
    status: "ok",
    open_alerts: [],
    last_seen_at: "2026-12-30T11:48:00Z",
    bat: 12.6,
    solar: 13.1,
    rssi: -71,
    lat: 27.7,
    lon: 85.3,
    dispenses_today: 3,
    litres_today: 60,
    ...overrides,
});

const devices = [
    device({}),
    device({
        device_id: "22222222-2222-2222-2222-222222222222",
        name: "Tap 2",
        status: "warning",
        open_alerts: ["moved"],
        litres_today: null,
        bat: null,
    }),
];
const now = new Date("2026-12-30T12:00:00Z");

describe("TapTable", () => {
    // After the last test has been cleaned up, so no mounted component sees the change.
    afterAll(() => i18n.changeLanguage("en"));

    it("shows status as text with an icon, and a dash for missing values", async () => {
        await act(async () => {
            await i18n.changeLanguage("en");
        });
        const onSelect = jest.fn();
        const { container } = render(
            <TapTable devices={devices} selectedId={null} onSelect={onSelect} language="en" now={now} />
        );

        expect(screen.getByText("OK")).toBeInTheDocument();
        expect(screen.getByText("Warning")).toBeInTheDocument();
        expect(container.querySelectorAll(".tap-status-chip svg")).toHaveLength(2);
        expect(screen.getAllByText("12 min ago")).toHaveLength(2);
        expect(screen.getByText("12.60")).toBeInTheDocument();
        expect(screen.getAllByText("—")).toHaveLength(2); // battery and litres of Tap 2
        expect(screen.getByText("Moved")).toBeInTheDocument();

        fireEvent.click(screen.getByText("Tap 2"));
        expect(onSelect).toHaveBeenCalledWith("22222222-2222-2222-2222-222222222222");
    });

    it("uses Devanagari digits in the Nepali UI", async () => {
        await act(async () => {
            await i18n.changeLanguage("nep");
        });
        render(<TapTable devices={devices} selectedId={devices[0].device_id} onSelect={() => {}} language="nep" now={now} />);

        expect(screen.getByText("ठीक छ")).toBeInTheDocument();
        expect(screen.getByText("१२.६०")).toBeInTheDocument();
        expect(screen.getAllByText("-७१")).toHaveLength(2);
        expect(screen.getAllByText("१२ मिनेट अघि")).toHaveLength(2);
    });
});
