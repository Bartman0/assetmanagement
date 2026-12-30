import { Dispatch } from "redux";
import { AppThunk } from "../..";
import { apiList } from "../../actionNames";
import initDefaultAction, { APIResponseDetail } from "../../helper/default-action";
import initDefaultReducer from "../../helper/default-reducer";
import initialState from "../../helper/default-state";

/** Worked out on the server; "unassigned" is never sent for a scheme, but is handled. */
export type TapStatus = "ok" | "warning" | "silent" | "unassigned";

/** A tap in GET telemetry/devices/ (not paginated). */
export type TapDevice = {
    device_id: string;
    name: string;
    label: string;
    status: TapStatus | string;
    /** Kinds of the open alerts, e.g. "low_battery". */
    open_alerts: string[];
    /** ISO 8601, or null if never heard from. */
    last_seen_at: string | null;
    bat: number | null;
    solar: number | null;
    rssi: number | null;
    lat: number | null;
    lon: number | null;
    dispenses_today: number | null;
    litres_today: number | null;
};

const apiDetails = Object.freeze(apiList.telemetry.getTapDevices);

export default function getTapDevicesReducer(state = initialState, action: DefaultAction): DefaultState<TapDevice[]> {
    const stateCopy = Object.assign({}, state);
    const actionName = apiDetails.actionName;

    return initDefaultReducer(actionName, action, stateCopy);
}

export const getTapDevicesAction = (): AppThunk<APIResponseDetail<TapDevice[]>> => async (dispatch: Dispatch) => {
    return await initDefaultAction(apiDetails, dispatch, { disableSuccessToast: true });
};
