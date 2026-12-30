import React from "react";
import { useTranslation } from "react-i18next";
import { TapIcon } from "./StatusChip";
import "./Taps.scss";

/** "Measured by TokenTap", with a tap icon: a supply record that came from the taps. */
const TokenTapBadge = () => {
  const { t } = useTranslation(["home"]);
  return (
    <span className="tokentap-badge">
      <TapIcon name="tap" size={13} />
      <span>{t("home:measuredByTokenTap")}</span>
    </span>
  );
};

export default TokenTapBadge;
