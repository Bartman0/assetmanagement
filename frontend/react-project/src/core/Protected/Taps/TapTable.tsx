import React from "react";
import { useTranslation } from "react-i18next";
import { TapDevice } from "store/modules/telemetry/getTapDevices";
import StatusChip from "./StatusChip";
import {
  ALERT_KIND_KEYS,
  formatLastSeen,
  formatTapNumber,
  formatUtcDateTime,
  lastSeen,
  MISSING_VALUE,
} from "./tapUtils";

interface Props {
  devices: TapDevice[];
  selectedId: string | null;
  onSelect: (deviceId: string) => void;
  language: string;
  now: Date;
}

/** Translated alert kind; a kind this page doesn't know is shown as the server sent it. */
export const useAlertKindLabel = () => {
  const { t } = useTranslation(["taps"]);
  return (kind: string, fallback?: string) =>
    ALERT_KIND_KEYS[kind] ? t("taps:" + ALERT_KIND_KEYS[kind]) : fallback || kind;
};

const TapTable = ({ devices, selectedId, onSelect, language, now }: Props) => {
  const { t } = useTranslation(["taps"]);
  const alertKindLabel = useAlertKindLabel();

  return (
    <div className="data-table">
      <div className="table-responsive">
        <table className="table mt-2 tap-table">
          <thead>
            <tr>
              <th style={{ borderRadius: "5px 0 0 0" }}>{t("taps:columns.name")}</th>
              <th>{t("taps:columns.status")}</th>
              <th>{t("taps:columns.lastSeen")}</th>
              <th className="text-right">{t("taps:columns.battery")}</th>
              <th className="text-right">{t("taps:columns.signal")}</th>
              <th className="text-right">{t("taps:columns.litresToday")}</th>
              <th style={{ borderRadius: "0 5px 0 0" }}>{t("taps:columns.openAlerts")}</th>
            </tr>
          </thead>
          <tbody>
            {devices.map((device) => {
              const selected = device.device_id === selectedId;
              return (
                <tr
                  key={device.device_id}
                  className={`tap-row${selected ? " tap-row--selected" : ""}`}
                  onClick={() => onSelect(device.device_id)}
                  aria-selected={selected}
                >
                  <td>
                    <button
                      type="button"
                      className="btn btn-link p-0 tap-row__name"
                      onClick={(e) => {
                        e.stopPropagation();
                        onSelect(device.device_id);
                      }}
                    >
                      {device.name}
                    </button>
                  </td>
                  <td>
                    <StatusChip status={device.status} />
                  </td>
                  <td title={formatUtcDateTime(device.last_seen_at, language)}>
                    {formatLastSeen(lastSeen(device.last_seen_at, now), t, language)}
                  </td>
                  <td className="text-right">{formatTapNumber(device.bat, 2, language) || MISSING_VALUE}</td>
                  <td className="text-right">{formatTapNumber(device.rssi, 0, language) || MISSING_VALUE}</td>
                  <td className="text-right">{formatTapNumber(device.litres_today, 0, language) || MISSING_VALUE}</td>
                  <td>
                    {device.open_alerts && device.open_alerts.length
                      ? device.open_alerts.map((kind) => alertKindLabel(kind)).join(", ")
                      : t("taps:noAlerts")}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
};

export default TapTable;
