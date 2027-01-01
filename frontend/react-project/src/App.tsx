import { AppToastContainer } from "components/React/ToastNotifier/ToastNotifier";
import React, { useEffect } from "react";
import { useDispatch, useSelector } from "react-redux";
import type { AppDispatch } from "store";
import appRoutes from "routes/routes";
import AppRoutes from "routes/AppRoutes";
import TokenService from "services/jwt-token/jwt-token";
import { geti18nLanguage, switchI18nLanguage } from "store/modules/i18n/i18n";
import { addUserDetails } from "store/modules/userDetails";
import { RootState } from "store/root-reducer";
import "./App.scss";
import { Helmet } from 'react-helmet-async';

function App() {
  const {
    i18nextData: { languageType },
  } = useSelector((state: RootState) => ({ i18nextData: state.i18nextData }));
  const dispatch = useDispatch<AppDispatch>();

  useEffect(() => {
    // Initialize i18n during mount as dynamic import
    // Synchronizing i18 state with redux state
    import("./i18n/i18n").then((i18n) => {
      const persistedLanguage = geti18nLanguage();

      if (persistedLanguage && persistedLanguage !== languageType) {
        dispatch(switchI18nLanguage(persistedLanguage));
        i18n.default.changeLanguage(persistedLanguage);
      } else if (i18n.default.language !== languageType) {
        i18n.default.changeLanguage(languageType);
      }
    });
  }, [languageType, dispatch]);

  // Disable Console
  useEffect(() => {
    // Disable Console during production
    if (import.meta.env.PROD) {
      console.log = function () {};
      window.console.log =
        window.console.debug =
        window.console.info =
        window.console.error =
          function () {
            return false;
          };
    }
  }, []);

  //fetch token from localstorage and set details on reducer
  useEffect(() => {
    const userDetails = TokenService.getAccessToken();
    dispatch(addUserDetails(userDetails));
  }, [dispatch]);

  const [ title, setTitle ] = React.useState<any>();

  useEffect(() => {
    var path = window.location.href;
    const arr = path.split('/')

    for (let i = 0; i < arr.length; i++) {
      const element = arr[i];
      if (element === 'auth') {
        const ele = (<Helmet>
          <title>AMS | Config</title>
        </Helmet>)
        setTitle(ele)
      }else if(element === 'scheme'){
        const ele = (<Helmet>
          <title>AMS | Dashboard</title>
        </Helmet>)
        setTitle(ele)
      }
    }

  }, [])

  return (
    <>
    {title}
      <AppToastContainer />
      <AppRoutes routes={appRoutes} />
    </>
  );
}

export default App;
