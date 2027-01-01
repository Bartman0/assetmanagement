import { GeneralCard } from "components/UI/GeneralCard";
import React, { useCallback, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { connect, ConnectedProps } from "react-redux";
import { Navigate, useLocation, useNavigate, useParams } from "react-router";
import { getTapDevicesAction, TapDevice } from "store/modules/telemetry/getTapDevices";
import { RootState } from "store/root-reducer";
import { apiErrorMessage } from "utils/utilsFunction/api-error";
import TapDetail from "./TapDetail";
import TapMap from "./TapMap";
import TapTable from "./TapTable";
import "./Taps.scss";

const TAPS_PATH = "/auth/taps";

interface Props extends PropsFromRedux {}

/** The address of the taps page, or of one tap's details. */
const tapsPath = (deviceId: string | null) =>
  deviceId ? `${TAPS_PATH}/${encodeURIComponent(deviceId)}` : TAPS_PATH;

/**
 * TokenTap taps of the logged-in user's scheme (docs/plan-mqtt-ingestion.md, phase 7):
 * a table, a map, and the details of the selected tap (/auth/taps/<id>).
 */
const Taps = (props: Props) => {
  const { t } = useTranslation(["taps"]);
  const navigate = useNavigate();
  const location = useLocation();
  const selectedId = useParams().deviceId ?? null;
  // Before React Router 7 the details were at /auth/taps?device=<id>; links to that still work.
  const legacyId = selectedId ? null : new URLSearchParams(location.search).get("device");

  // "Last seen" is relative to this; it moves on every minute.
  const [now, setNow] = useState(new Date());
  useEffect(() => {
    const timer = setInterval(() => setNow(new Date()), 60 * 1000);
    return () => clearInterval(timer);
  }, []);

  const { getTapDevicesAction } = props;
  const load = useCallback(() => {
    setNow(new Date());
    getTapDevicesAction();
  }, [getTapDevicesAction]);

  useEffect(() => {
    load();
  }, [load]);

  const select = (deviceId: string | null) => navigate(tapsPath(deviceId));

  if (legacyId) {
    return <Navigate to={tapsPath(legacyId)} replace />;
  }

  // On failure the reducer holds the error body instead of the list.
  const devices: TapDevice[] = Array.isArray(props.devices) ? props.devices : [];
  const failed = props.isFailed;
  const errorText = failed ? apiErrorMessage(props.devices, t("taps:loadErrorGeneric")) : "";
  const selectedDevice = devices.find((device) => device.device_id === selectedId);

  return (
    <div className="container py-3 taps-page">
      <div className="row">
        <div className="col-lg-12">
          <GeneralCard title={t("taps:title")}>
            <div className="d-flex justify-content-between align-items-center flex-wrap mb-2">
              <p className="text-muted mb-2">{t("taps:intro")}</p>
              <button type="button" className="btn custom-btn" onClick={load} disabled={props.loading}>
                {t("taps:refresh")}
              </button>
            </div>

            {props.loading && !devices.length ? (
              <p className="text-muted">{t("taps:loading")}</p>
            ) : failed ? (
              <p className="tap-error" role="alert">
                {t("taps:loadError", { message: errorText })}
              </p>
            ) : !devices.length ? (
              <p className="text-muted">{t("taps:empty")}</p>
            ) : (
              <>
                <TapTable
                  devices={devices}
                  selectedId={selectedId}
                  onSelect={(id) => select(id)}
                  language={props.language}
                  now={now}
                />
                {!selectedId && <p className="text-muted small mb-0">{t("taps:selectHint")}</p>}
              </>
            )}
          </GeneralCard>
        </div>

        {selectedId && (
          <div className="col-lg-12 mt-3">
            <GeneralCard title={t("taps:detail.title")}>
              <TapDetail
                deviceId={selectedId}
                device={selectedDevice}
                language={props.language}
                now={now}
                onClose={() => select(null)}
              />
            </GeneralCard>
          </div>
        )}

        {!failed && !(props.loading && !devices.length) && (
          <div className="col-lg-12 mt-3">
            <GeneralCard title={t("taps:map.title")}>
              <TapMap
                devices={devices}
                schemeLatitude={props.schemeDetails?.latitude}
                schemeLongitude={props.schemeDetails?.longitude}
                selectedId={selectedId}
                onSelect={(id) => select(id)}
              />
            </GeneralCard>
          </div>
        )}
      </div>
    </div>
  );
};

const mapStateToProps = (state: RootState) => ({
  language: state.i18nextData.languageType,
  devices: state.telemetry.tapDevicesData.data as TapDevice[] | null,
  loading: state.telemetry.tapDevicesData.isFetching,
  isFailed: state.telemetry.tapDevicesData.isFailed,
  schemeDetails: state.waterSchemeData.waterSchemeDetailsData.data,
});

const mapDispatchToProps = {
  getTapDevicesAction,
};

const connector = connect(mapStateToProps, mapDispatchToProps);

type PropsFromRedux = ConnectedProps<typeof connector>;

export default connector(Taps);
