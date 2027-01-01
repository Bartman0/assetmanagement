import React from "react";
import { createRoot } from "react-dom/client";
import { Provider } from "react-redux";
import { HashRouter } from "react-router";
import { HelmetProvider } from "react-helmet-async";

import store from "./store";
import App from "./App";
import SimpleReactLightbox from "simple-react-lightbox";

// StrictMode (development only) renders twice and runs effects twice, to find effects that don't
// clean up after themselves (docs/plan-react-upgrade.md, step 2).
createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <HelmetProvider>
      <SimpleReactLightbox>
        <Provider store={store}>
          <HashRouter>
            <App />
          </HashRouter>
        </Provider>
      </SimpleReactLightbox>
    </HelmetProvider>
  </React.StrictMode>
);
