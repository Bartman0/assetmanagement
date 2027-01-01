import React from "react";
import { Navigate, Outlet } from "react-router";

import useAuthentication from "services/authentication/AuthenticationService";

/**
 * Layout route around the pages that need a login (type "authorized" in routes.ts): without a
 * session it sends the user to the login page, so those pages never mount and never call the API.
 */
const PrivateRoute = () => {
    const { isAuthenticated } = useAuthentication();

    return isAuthenticated() ? <Outlet /> : <Navigate to="/login" replace />;
};

export default PrivateRoute;
