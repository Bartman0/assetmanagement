// @ts-nocheck
import React, { Suspense } from 'react'
import { Provider } from 'react-redux'
import { HashRouter } from 'react-router'
import { HelmetProvider } from 'react-helmet-async'
import { applyMiddleware, legacy_createStore as createStore } from 'redux';
import { thunk } from 'redux-thunk';
import { render as rtlRender } from '@testing-library/react';

import rootReducer from '../../store/root-reducer';

/**
 * Renders ui inside the app's providers, as in index.tsx: Helmet, a fresh Redux store and a HashRouter.
 * route is the address to start at; read the address afterwards from window.location.hash
 * (the app itself also reads window.location).
 */
function render(
    ui,
    {
        store = createStore(rootReducer, applyMiddleware(thunk)),
        route = '/',
        ...renderOptions
    } = {}
) {
    window.location.hash = `#${route}`;

    function Wrapper({ children }) {
        return (
            <HelmetProvider>
                <Provider store={store}>
                    <HashRouter>
                        <Suspense fallback="...">
                            {children}
                        </Suspense>
                    </HashRouter>
                </Provider>
            </HelmetProvider>
        )
    }

    return { ...rtlRender(ui, { wrapper: Wrapper, ...renderOptions }), store }
}

export * from '@testing-library/react'

export { render };
