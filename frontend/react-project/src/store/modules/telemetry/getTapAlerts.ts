import { Dispatch } from "redux";
import { AppThunk } from "../..";
import { apiList } from "../../actionNames";
import initDefaultAction, { APIResponseDetail } from "../../helper/default-action";
import initDefaultReducer from "../../helper/default-reducer";
import initialState from "../../helper/default-state";

/** An alert in GET telemetry/alerts/. */
export type TapAlert = {
    id: number;
    device_id: string;
    device_name: string;
    /** "low_battery", "not_charging", "silent" or "moved". */
    kind: string;
    /** English label from the server. */
    kind_label: string;
    opened_at: string;
    resolved_at: string | null;
    is_open: boolean;
    notification: number | null;
};

const apiDetails = Object.freeze(apiList.telemetry.getTapAlerts);

export default function getTapAlertsReducer(state = initialState, action: DefaultAction): DefaultState<TapAlert[]> {
    const stateCopy = Object.assign({}, state);
    const actionName = apiDetails.actionName;

    return initDefaultReducer(actionName, action, stateCopy);
}

/** Open alerts, optionally of one tap. */
export const getOpenTapAlertsAction = (deviceId?: string): AppThunk<APIResponseDetail<TapAlert[]>> => async (dispatch: Dispatch) => {
    const params: { [key: string]: Primitive } = { open: "true" };
    if (deviceId) {
        params.device_id = deviceId;
    }
    return await initDefaultAction(apiDetails, dispatch, { disableSuccessToast: true, params });
};
