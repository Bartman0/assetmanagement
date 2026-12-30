import { combineReducers } from "redux";
import tapDevicesData from "./getTapDevices";
import tapDailyData from "./getTapDaily";
import tapAlertsData from "./getTapAlerts";

const telemetryReducer = combineReducers({
    tapDevicesData,
    tapDailyData,
    tapAlertsData,
});

export default telemetryReducer;
