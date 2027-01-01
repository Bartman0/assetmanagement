// @ts-nocheck
import React, { Suspense } from 'react'
import { Provider } from 'react-redux'
import { Router } from 'react-router-dom'
import { createMemoryHistory, History } from 'history'
import { applyMiddleware, legacy_createStore as createStore } from 'redux';
import { thunk } from 'redux-thunk';
import { render as rtlRender } from '@testing-library/react';

import rootReducer from '../../store/root-reducer';

/**
 * Renders ui inside the app's providers: a fresh Redux store and a router.
 * Pass history (e.g. createHashHistory()) to control or inspect the location.
 */
function render(
    ui,
    {
        store = createStore(rootReducer, applyMiddleware(thunk)),
        history = createMemoryHistory() as History,
        ...renderOptions
    } = {}
) {
    function Wrapper({ children }) {
        return (
            <Provider store={store}>
                <Router history={history}>
                    <Suspense fallback="...">
                        {children}
                    </Suspense>
                </Router>
            </Provider>
        )
    }

    return { ...rtlRender(ui, { wrapper: Wrapper, ...renderOptions }), store, history }
}

export * from '@testing-library/react'

export { render };
