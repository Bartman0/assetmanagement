import { Dispatch } from "redux";
import { AppThunk } from "../..";
import { apiList } from "../../actionNames";
import initDefaultAction, { APIResponseDetail } from "../../helper/default-action";
import initDefaultReducer from "../../helper/default-reducer";
import initialState from "../../helper/default-state";

/** One UTC day of a tap in GET telemetry/devices/{id}/daily/; days without data are absent. */
export type TapDailyUsage = {
    /** 'YYYY-MM-DD', a UTC day. */
    date: string;
    dispenses: number;
    litres: number;
    /** False when the day isn't over, or the counter reset or the tap was silent that day. */
    complete: boolean;
    counter_start: number | null;
    counter_end: number | null;
};

const apiDetails = Object.freeze(apiList.telemetry.getTapDaily);

export default function getTapDailyReducer(state = initialState, action: DefaultAction): DefaultState<TapDailyUsage[]> {
    const stateCopy = Object.assign({}, state);
    const actionName = apiDetails.actionName;

    return initDefaultReducer(actionName, action, stateCopy);
}

/**
 * Daily litres of one tap, oldest first.
 * @param date_from first UTC day, 'YYYY-MM-DD'
 * @param date_to last UTC day, 'YYYY-MM-DD'
 */
export const getTapDailyAction = (deviceId: string, date_from: string, date_to: string): AppThunk<APIResponseDetail<TapDailyUsage[]>> => async (dispatch: Dispatch) => {
    return await initDefaultAction(apiDetails, dispatch, { disableSuccessToast: true, pathVariables: { deviceId }, params: { date_from, date_to } });
};
