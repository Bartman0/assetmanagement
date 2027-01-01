import GeneralChart from "components/UI/Charts/General";
import React, { useEffect, useMemo, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { useDispatch } from "react-redux";
import type { AppDispatch } from "store";
import { getOpenTapAlertsAction, TapAlert } from "store/modules/telemetry/getTapAlerts";
import { getTapDailyAction, TapDailyUsage } from "store/modules/telemetry/getTapDaily";
import { TapDevice } from "store/modules/telemetry/getTapDevices";
import { apiErrorMessage } from "utils/utilsFunction/api-error";
import { getTodayUTC } from "utils/utilsFunction/date-converter";
import StatusChip from "./StatusChip";
import { useAlertKindLabel } from "./TapTable";
import { buildDailyChartOption } from "./tapChart";
import {
  chartRange,
  fillDailySeries,
  formatLastSeen,
  formatTapNumber,
  formatUtcDateTime,
  lastSeen,
  localizeDigits,
  MISSING_VALUE,
  toLatLon,
} from "./tapUtils";

interface Props {
  deviceId: string;
  /** The tap from the list; undefined when it isn't in the user's scheme. */
  device?: TapDevice;
  language: string;
  now: Date;
  onClose: () => void;
}

type Loaded<T> = { loading: boolean; data: T | null; error: string };

const TapDetail = ({ deviceId, device, language, now, onClose }: Props) => {
  const { t } = useTranslation(["taps"]);
  const dispatch = useDispatch<AppDispatch>();
  const alertKindLabel = useAlertKindLabel();

  const [today, setToday] = useState(getTodayUTC());
  const [daily, setDaily] = useState<Loaded<TapDailyUsage[]>>({ loading: true, data: null, error: "" });
  const [alerts, setAlerts] = useState<Loaded<TapAlert[]>>({ loading: true, data: null, error: "" });
  // Answers for a tap that is no longer selected are ignored.
  const current = useRef(deviceId);
  const container = useRef<HTMLDivElement>(null);

  useEffect(() => {
    current.current = deviceId;
    // A tap picked on the map: bring its details into view.
    if (container.current && container.current.scrollIntoView) {
      container.current.scrollIntoView({ behavior: "smooth", block: "start" });
    }
    const day = getTodayUTC();
    const { dateFrom, dateTo } = chartRange(day);
    setToday(day);
    setDaily({ loading: true, data: null, error: "" });
    setAlerts({ loading: true, data: null, error: "" });

    const generic = t("taps:loadErrorGeneric");
    (dispatch(getTapDailyAction(deviceId, dateFrom, dateTo)) as any).then((res: any) => {
      if (current.current !== deviceId) return;
      setDaily(
        res && res.status === 200 && Array.isArray(res.data)
          ? { loading: false, data: res.data, error: "" }
          : { loading: false, data: null, error: apiErrorMessage(res && res.data, generic) }
      );
    });
    (dispatch(getOpenTapAlertsAction(deviceId)) as any).then((res: any) => {
      if (current.current !== deviceId) return;
      setAlerts(
        res && res.status === 200 && Array.isArray(res.data)
          ? { loading: false, data: res.data, error: "" }
          : { loading: false, data: null, error: apiErrorMessage(res && res.data, generic) }
      );
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [deviceId]);

  const points = useMemo(() => fillDailySeries(daily.data, today), [daily.data, today]);
  const chartOption = useMemo(
    () =>
      buildDailyChartOption(
        points,
        {
          litres: t("taps:detail.litres"),
          tokens: t("taps:detail.dispenses"),
          noData: t("taps:detail.chartNoData"),
          incomplete: t("taps:detail.chartIncomplete"),
        },
        language
      ),
    [points, language, t]
  );
  const hasData = points.some((p) => p.litres !== null);
  const hasIncomplete = points.some((p) => p.complete === false);
  const total = points.reduce((sum, p) => sum + (p.litres || 0), 0);
  const max = points.reduce((most, p) => Math.max(most, p.litres || 0), 0);

  const position = device ? toLatLon(device.lat, device.lon) : null;
  const value = (number: number | null | undefined, decimals: number, unit = "") => {
    const text = formatTapNumber(number, decimals, language);
    return text === null ? MISSING_VALUE : text + unit;
  };

  return (
    <div className="tap-detail" ref={container}>
      <div className="d-flex justify-content-between align-items-start mb-3">
        <div>
          <h5 className="mb-1">{device ? device.name : deviceId}</h5>
          {device && <StatusChip status={device.status} />}
        </div>
        <button type="button" className="btn custom-btn-outlined" onClick={onClose}>
          {t("taps:detail.close")}
        </button>
      </div>

      {!device && <p className="text-muted">{t("taps:detail.notFound")}</p>}

      {device && (
        <>
          <h6>{t("taps:detail.latest")}</h6>
          <dl className="row tap-detail__values">
            <dt className="col-sm-4">{t("taps:columns.lastSeen")}</dt>
            <dd className="col-sm-8">
              {formatLastSeen(lastSeen(device.last_seen_at, now), t, language)}
              {device.last_seen_at && ` (${formatUtcDateTime(device.last_seen_at, language)})`}
            </dd>
            <dt className="col-sm-4">{t("taps:columns.battery")}</dt>
            <dd className="col-sm-8">{value(device.bat, 2)}</dd>
            <dt className="col-sm-4">{t("taps:detail.solar")}</dt>
            <dd className="col-sm-8">{value(device.solar, 2)}</dd>
            <dt className="col-sm-4">{t("taps:columns.signal")}</dt>
            <dd className="col-sm-8">{value(device.rssi, 0)}</dd>
            <dt className="col-sm-4">{t("taps:columns.litresToday")}</dt>
            <dd className="col-sm-8">{value(device.litres_today, 0)}</dd>
            <dt className="col-sm-4">{t("taps:detail.tokensToday")}</dt>
            <dd className="col-sm-8">{value(device.dispenses_today, 0)}</dd>
            <dt className="col-sm-4">{t("taps:detail.position")}</dt>
            <dd className="col-sm-8">
              {position
                ? localizeDigits(position[0].toFixed(5) + ", " + position[1].toFixed(5), language)
                : MISSING_VALUE}
            </dd>
          </dl>
        </>
      )}

      <h6 className="mt-3">{t("taps:detail.alerts")}</h6>
      {alerts.loading ? (
        <p className="text-muted">{t("taps:loading")}</p>
      ) : alerts.error ? (
        <p className="tap-error" role="alert">{alerts.error}</p>
      ) : alerts.data && alerts.data.length ? (
        <ul className="tap-detail__alerts">
          {alerts.data.map((alert) => (
            <li key={alert.id}>
              <strong>{alertKindLabel(alert.kind, alert.kind_label)}</strong>{" "}
              <span className="text-muted">
                {t("taps:detail.alertSince", { time: formatUtcDateTime(alert.opened_at, language) })}
              </span>
            </li>
          ))}
        </ul>
      ) : (
        <p className="text-muted">{t("taps:detail.alertsNone")}</p>
      )}

      <h6 className="mt-3">{t("taps:detail.chartTitle")}</h6>
      {daily.loading ? (
        <p className="text-muted">{t("taps:loading")}</p>
      ) : daily.error ? (
        <p className="tap-error" role="alert">{daily.error}</p>
      ) : !hasData ? (
        <p className="text-muted">{t("taps:detail.chartEmpty")}</p>
      ) : (
        <>
          <p className="visually-hidden">
            {t("taps:detail.chartSummary", {
              total: formatTapNumber(total, 0, language),
              max: formatTapNumber(max, 0, language),
            })}
          </p>
          <div aria-hidden="true">
            <GeneralChart options={chartOption} minHeight={320} />
          </div>
          <ul className="tap-chart-legend list-unstyled small mb-0">
            <li>
              <span className="tap-chart-legend__swatch tap-chart-legend__swatch--complete" /> {t("taps:detail.chartLegendComplete")}
            </li>
            {hasIncomplete && (
              <li>
                <span className="tap-chart-legend__swatch tap-chart-legend__swatch--incomplete" /> {t("taps:detail.chartLegendIncomplete")}
              </li>
            )}
          </ul>
        </>
      )}
    </div>
  );
};

export default TapDetail;
