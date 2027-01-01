import React, { Suspense } from "react";
import { Route, Routes } from "react-router";

import ErrorBoundary from "components/React/ErrorBoundary/ErrorBoundary";
import FallbackLoader from "components/React/FallbackLoader/FallbackLoader";
import useAuthentication from "services/authentication/AuthenticationService";
import PrivateRoute from "./PrivateRoute/PrivateRoute";

/**
 * <Route> elements for the routes of routes.ts. Every page gets its own error boundary, as
 * before. The "authorized" routes of one level go together under one PrivateRoute, and the
 * login route is left out when the user is logged in (then /login is the not-found page, as it
 * was with React Router 5).
 */
function renderRoutes(routes: CustomRoute[], authenticated: boolean): React.ReactNode[] {
    const toRoute = (route: CustomRoute, index: number) => {
        const Page = route.component;
        return (
            <Route
                key={route.path ?? `layout-${index}`}
                path={route.path}
                element={
                    <ErrorBoundary>
                        <Page />
                    </ErrorBoundary>
                }
            >
                {route.children && renderRoutes(route.children, authenticated)}
            </Route>
        );
    };

    const open = routes.filter(
        (route) => route.type !== "authorized" && !(route.type === "login" && authenticated)
    );
    const authorized = routes.filter((route) => route.type === "authorized");

    return [
        ...open.map(toRoute),
        authorized.length > 0 && (
            <Route key="authorized" element={<PrivateRoute />}>
                {authorized.map(toRoute)}
            </Route>
        ),
    ];
}

/** The app's pages (routes.ts) for the current session. */
const AppRoutes = ({ routes }: { routes: CustomRoute[] }) => {
    const { isAuthenticated } = useAuthentication();

    return (
        <Suspense fallback={<FallbackLoader />}>
            <Routes>{renderRoutes(routes, isAuthenticated())}</Routes>
        </Suspense>
    );
};

export default AppRoutes;
