import React, { useState, useEffect } from "react";
import { shallowEqual, useDispatch, useSelector } from "react-redux";
import type { AppDispatch } from "store";
import { getNumberByLanguage, i18nLanguages } from "../../../../i18n/i18n";
import { switchI18nLanguage } from "../../../../store/modules/i18n/i18n";
import { logoutAction, RootState } from "../../../../store/root-reducer";
import NEP from "assets/images/USAFLAG.png";
import ENG from "assets/images/NPFLAG.png";
import { Dropdown, DropdownItem, DropdownMenu, DropdownToggle } from "reactstrap";
import useAuthentication from "services/authentication/AuthenticationService";
import { getWaterSchemeDetailsAction } from "store/modules/waterScheme/waterSchemeDetails";
import { getTodayUTC } from "utils/utilsFunction/date-converter";

interface Props {
  sidebarToggle: boolean;
  setsidebarToggle: (state: boolean) => void;
}
const Header = (props: Props) => {
  const { sidebarToggle, setsidebarToggle } = props;
  const { isAuthenticated } = useAuthentication();

  const i18nextData = useSelector((state: RootState) => state.i18nextData, shallowEqual);
  const help = useSelector(
    (state: RootState) => state.waterSchemeData.waterSchemeDetailsData.data?.help_url
  );

  // const web_dashboard = useSelector(
  //   (state: RootState) => state.waterSchemeData.waterSchemeDetailsData.data?.web_dashboard_link
  //   );

  const dispatch = useDispatch<AppDispatch>();

  const userDetails = useSelector((state: RootState) => state.userDetails);

  const initLogout = () => dispatch(logoutAction());

  const [dropdownOpen, setDropdownOpen] = useState(false);
  const toggle = () => setDropdownOpen((prevState) => !prevState);

  const [isDashboard, setIsDashboard] = useState<any>();

  const togglesidebar = () => setsidebarToggle(!sidebarToggle);

  React.useEffect(() => {
    if (userDetails?.slug) {
      dispatch(getWaterSchemeDetailsAction(userDetails?.slug));
    }
  }, [userDetails]);

  const web_dashboard = useSelector(
    (state: RootState) => state.waterSchemeData.waterSchemeDetailsData.data?.web_dashboard_link
  );

  const dashboard_link = () => {
    var path = window.location.href;
    const arr = path.split('/')

    for (let i = 0; i <= arr.length; i++) {
      const element = arr[i];
      if (element === 'auth') {
        
        var ele = (<a href={web_dashboard} >Web Dashboard</a>)
        return ele
      }
    }
  }

  return (
    <header className="header">
      <div className="d-flex justify-content-between align-items-center">
        <div className="d-flex align-items-center">
          <a className="ic-menu text-white toggler" onClick={togglesidebar}></a>
        </div>
        <div className="list list__inline list-separator">
          <div className="list-help_info">
            <a href={help} target="_blank" >Help ?</a>
          </div>
          <div className="list-dashboard_info">
            {/* <a href={web_dashboard} >Web Dashboard</a> */}
            {dashboard_link()}
          </div>

          <div className="d-flex align-items-center">
            <i className="ic-calendar  me-1"> </i>

            <span className="des">
              {getNumberByLanguage(getTodayUTC())}
            </span>
          </div>
          {isAuthenticated() && (
            // inNavbar: Bootstrap's CSS places the menu under the toggle, not Popper. reactstrap 9's
            // react-popper 2.3 loses the toggle under React 19's StrictMode (development only), and
            // the menu then covers the toggle (docs/plan-react-upgrade.md, step 6).
            <Dropdown isOpen={dropdownOpen} toggle={toggle} tag="div" className="ms-3" inNavbar>
              <DropdownToggle className="auth" tag="a" role="button">
                <div className="textbox me-2">
                  <h6 className="username">{userDetails?.name}</h6>
                </div>
                <i className="ic-dropdown"></i>
              </DropdownToggle>
              <DropdownMenu end>

                <DropdownItem onClick={initLogout} className="dropdown-item text-danger">
                  <i className="ic-logout"> </i>
                  Logout
                </DropdownItem>
              </DropdownMenu>
            </Dropdown>
          )}
          <div className="d-flex align-items-center">
            <a
              className="btn p-0 des"
              onClick={() => {
                const switchlang = i18nLanguages.find((lang) => lang !== i18nextData.languageType);
                if (switchlang) {
                  dispatch(switchI18nLanguage(switchlang));
                }
              }}
            >
              {
                {
                  en: <img src={ENG} className="header-img" />,
                  nep: <img src={NEP} className="header-img" />,
                }[i18nextData.languageType]
              }
            </a>
          </div>
        </div>
      </div>
    </header>
  );
};

export default Header;
