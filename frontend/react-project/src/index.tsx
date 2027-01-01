import React from "react";
import { createRoot } from "react-dom/client";
import { Provider } from "react-redux";
import { HashRouter } from "react-router-dom";

import store from "./store";
import App from "./App";
import SimpleReactLightbox from "simple-react-lightbox";

// StrictMode (development only) renders twice and runs effects twice, to find effects that don't
// clean up after themselves (docs/plan-react-upgrade.md, step 2).
createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <SimpleReactLightbox>
      <Provider store={store}>
        <HashRouter>
          <App />
        </HashRouter>
      </Provider>
    </SimpleReactLightbox>
  </React.StrictMode>
);
