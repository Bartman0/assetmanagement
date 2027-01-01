// legacy_createStore: Redux 5 marks createStore as deprecated in favour of Redux Toolkit's
// configureStore; this app keeps its own store pattern (docs/plan-react-upgrade.md, decision 4).
import { legacy_createStore as createStore, applyMiddleware, compose, Action } from 'redux';
import { thunk, ThunkAction } from 'redux-thunk';

import rootReducer, { RootState } from "./root-reducer";

const composeEnhancer = (!import.meta.env.PROD && typeof window !== 'undefined' && window.__REDUX_DEVTOOLS_EXTENSION_COMPOSE__ as typeof compose) || compose;
const middleware = applyMiddleware(thunk);

const store = createStore(rootReducer, composeEnhancer(middleware));
export default store;

/** dispatch with the thunk middleware: useDispatch<AppDispatch>() accepts thunks (AppThunk). */
export type AppDispatch = typeof store.dispatch;

/**
 * Redux Thunk Action extended with ReturnType
 */
export type AppThunk<ReturnType = void> = ThunkAction<ReturnType, RootState, unknown, Action<string>>