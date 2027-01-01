import FallbackLoader from "components/React/FallbackLoader/FallbackLoader";
import React, { ReactElement, Suspense, useState } from "react";
import { connect, ConnectedProps } from "react-redux";
import { Outlet, useLocation, useNavigate } from "react-router";
import useAuthentication from "services/authentication/AuthenticationService";
import TokenService from "services/jwt-token/jwt-token";
import { updateSchemeNameAction } from "store/modules/schemeName";
import { getSchemeYearIntervalsAction } from "store/modules/waterScheme/getYearIntervals";
import { getWaterSchemeDetailsAction } from "store/modules/waterScheme/waterSchemeDetails";
import { RootState } from "store/root-reducer";
import Header from "./Header/Header";
import Sidebar from "./Sidebar/Sidebar";
// import Footer from "./Footer/Footer";

interface Props extends PropsFromRedux {}

/** Layout route (routes.ts): the menu and header around the page of the current address. */
function Dashboard(props: Props): ReactElement {
  const navigate = useNavigate();
  const location = useLocation();
  const [sidebarToggle, setsidebarToggle] = useState(false);

  const { isAuthenticated } = useAuthentication();

  const getSchemeDetails = async () => {
    // The router's location, not window.location: the login guard (routes/PrivateRoute) may
    // already have moved the address on to /login when this effect runs.
    const segments = location.pathname.split("/");
    const containsSchemeInUrl = segments[1] === "scheme";

    if (containsSchemeInUrl) {
      const route = segments[2];
      const response = await props.getWaterSchemeDetailsAction(route);
      
      if (response.data && response.status !== 400) {
        props.updateSchemeNameAction(route);
        props.getSchemeYearIntervalsAction(props.langauge, route);
      } else {
        navigate("/", { replace: true });
      }
    } else if (isAuthenticated()) {
      const tokenData = TokenService.getAccessToken();
      const response = await props.getWaterSchemeDetailsAction(tokenData?.slug);

      if (response.data && response.status !== 400) {
        props.updateSchemeNameAction(tokenData?.slug);
        props.getSchemeYearIntervalsAction(props.langauge, tokenData?.slug);
      }
    } else if (location.pathname.includes("auth")) {
      navigate("/login", { replace: true });
    } else {
      navigate("/", { replace: true });
    }
  };

  // Runs again when the router's location changes, and reads only that location. Not
  // window.location: the address can change before the router moves on (a Redux update that
  // re-renders this component, or the login guard's redirect), and the effect then ran for the
  // new address while this page was still mounted (e.g. /auth/home without a session went to
  // /login and then on to /).
  React.useEffect(() => {
    if (window.location.hash && props.langauge) {
      getSchemeDetails();
    }
    // getSchemeDetails is a new function on every render; listing it would run this on every render.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [props.langauge, location.pathname, location.search]);

  return (
    <div
      className={`app theme-dark-blue ${sidebarToggle ? "toggled" : ""}`}
      style={{ position: "relative" }}
    >
      <Sidebar sidebarToggle={sidebarToggle} setsidebarToggle={setsidebarToggle} />
      <main className="stickyHeader">
        <Header sidebarToggle={sidebarToggle} setsidebarToggle={setsidebarToggle} />
        <div className="inner">
          <Suspense fallback={<FallbackLoader />}>
            <Outlet />
          </Suspense>
        </div>
      </main>
      {/* <main className="relativeFooter">
        <Footer />
      </main> */}
    </div>
  );
}

const mapStateToProps = (state: RootState) => ({
  langauge: state.i18nextData.languageType,
});

const mapDispatchToProps = {
  getWaterSchemeDetailsAction: getWaterSchemeDetailsAction,
  updateSchemeNameAction: updateSchemeNameAction,
  getSchemeYearIntervalsAction: getSchemeYearIntervalsAction,
};

const connector = connect(mapStateToProps, mapDispatchToProps);

type PropsFromRedux = ConnectedProps<typeof connector>;

export default connector(Dashboard);
