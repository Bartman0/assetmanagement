import React from "react";
import { useTranslation } from "react-i18next";
import { TAP_ICONS, TapIconName, tapStatusStyle } from "./tapUtils";

/** A status or TokenTap icon; decorative, the text next to it carries the meaning. */
export const TapIcon = ({ name, size = 16, className = "" }: { name: TapIconName; size?: number; className?: string }) => (
  <svg
    viewBox="0 0 24 24"
    width={size}
    height={size}
    aria-hidden="true"
    focusable="false"
    className={`tap-icon ${className}`}
  >
    <path fill="currentColor" d={TAP_ICONS[name]} />
  </svg>
);

/** Status chip: text and its own icon as well as colour. */
const StatusChip = ({ status }: { status: string | null | undefined }) => {
  const { t } = useTranslation(["taps"]);
  const style = tapStatusStyle(status);

  return (
    <span className="tap-status-chip" style={{ background: style.background, color: style.foreground }}>
      <TapIcon name={style.icon} size={14} />
      <span>{t("taps:" + style.labelKey)}</span>
    </span>
  );
};

export default StatusChip;
