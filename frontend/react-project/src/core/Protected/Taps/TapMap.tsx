import "leaflet/dist/leaflet.css";
import L from "leaflet";
import React, { useEffect } from "react";
import { useTranslation } from "react-i18next";
import { MapContainer, Marker, Popup, TileLayer, useMap } from "react-leaflet";
import { TapDevice } from "store/modules/telemetry/getTapDevices";
import StatusChip from "./StatusChip";
import { LatLon, tapMarkerHtml, toLatLon } from "./tapUtils";

const TILE_URL = "https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png";
const ATTRIBUTION = '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors';

// Markers are divIcons with the status colours and icon, so Leaflet's default marker
// images (which bundlers break) are never used.
const iconCache: { [key: string]: L.DivIcon } = {};
function markerIcon(status: string, selected: boolean): L.DivIcon {
  const key = status + (selected ? ":selected" : "");
  if (!iconCache[key]) {
    iconCache[key] = L.divIcon({
      className: "tap-marker",
      html: tapMarkerHtml(status, selected),
      iconSize: [30, 30],
      iconAnchor: [15, 15],
      popupAnchor: [0, -15],
    });
  }
  return iconCache[key];
}

/** Fits the map to the taps whenever their positions change. */
const FitToPositions = ({ positions }: { positions: LatLon[] }) => {
  const map = useMap();
  const key = JSON.stringify(positions);

  useEffect(() => {
    if (positions.length === 1) {
      map.setView(positions[0], 15);
    } else if (positions.length > 1) {
      map.fitBounds(L.latLngBounds(positions), { padding: [30, 30], maxZoom: 16 });
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);

  return null;
};

interface Props {
  devices: TapDevice[];
  /** The scheme's own position, used when no tap has one. */
  schemeLatitude: unknown;
  schemeLongitude: unknown;
  selectedId: string | null;
  onSelect: (deviceId: string) => void;
}

const TapMap = ({ devices, schemeLatitude, schemeLongitude, selectedId, onSelect }: Props) => {
  const { t } = useTranslation(["taps"]);

  const placed = devices
    .map((device) => ({ device, position: toLatLon(device.lat, device.lon) }))
    .filter((item): item is { device: TapDevice; position: LatLon } => item.position !== null);
  const unplaced = devices.filter((device) => toLatLon(device.lat, device.lon) === null);
  const schemePosition = toLatLon(schemeLatitude, schemeLongitude);

  if (!placed.length && !schemePosition) {
    return <p className="text-muted mb-0">{t("taps:map.noPosition")}</p>;
  }

  const positions = placed.map((item) => item.position);
  const centre: LatLon = positions.length ? positions[0] : (schemePosition as LatLon);

  return (
    <div>
      {!placed.length && <p className="text-muted">{t("taps:map.schemeCentre")}</p>}
      <MapContainer center={centre} zoom={positions.length ? 15 : 13} scrollWheelZoom={false} className="tap-map">
        <TileLayer url={TILE_URL} attribution={ATTRIBUTION} />
        <FitToPositions positions={positions} />
        {placed.map(({ device, position }) => (
          <Marker
            key={device.device_id}
            position={position}
            icon={markerIcon(device.status, device.device_id === selectedId)}
            title={device.name}
            alt={device.name}
            eventHandlers={{ click: () => onSelect(device.device_id) }}
          >
            <Popup>
              <div className="tap-map__popup">
                <strong>{device.name}</strong>
                <div className="mt-1">
                  <StatusChip status={device.status} />
                </div>
              </div>
            </Popup>
          </Marker>
        ))}
      </MapContainer>
      {placed.length > 0 && unplaced.length > 0 && (
        <p className="text-muted small mt-2 mb-0">
          {t("taps:map.withoutPosition", { names: unplaced.map((device) => device.name).join(", ") })}
        </p>
      )}
    </div>
  );
};

export default TapMap;
