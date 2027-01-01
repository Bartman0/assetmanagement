/// <reference types="vite/client" />

/**
 * REDUX DEVTOOLS EXTENSION INSTALLED IN BROWSER
 */
interface Window {
    __REDUX_DEVTOOLS_EXTENSION_COMPOSE__: any
}

/**
 * React Select Option Type
 */
interface OptionType { label: string; value: any }


/**
 * Default Redux Action
 */
type DefaultAction<TPayload = any> = {
    type: string;
    payload?: TPayload
}
interface DefaultState<TData = any> {
    data: TData;
    message: string;
    isFetching: boolean;
    isFailed: boolean;
    isSuccess: boolean;
}
interface DefaultDispatchType {
    progressDispatch: string;
    successDispatch: string;
    failureDispatch: string;
}

/**
 * A route of routes/routes.ts. A route with children and no path is a layout route: its
 * component renders the child pages through <Outlet>. type "authorized" needs a login, and
 * type "login" is only there without one (routes/AppRoutes.tsx).
 */
type CustomRoute = {
    path?: string;
    component: React.ComponentType<any>
    children?: CustomRoute[];
    type?: "login" | "authorized";
}

/**
 * 
 */
type TTranslationFunction = (key: string) => string

/**
 * Primitive types
 */
type Primitive = string | boolean | number;

