import React from 'react';
import { createHashHistory } from 'history';
import { render, screen, waitFor } from './utils/tests/test-wrapper-render';
import '@testing-library/jest-dom/extend-expect';

import App from './App';

// No backend in this test: every API call fails as if the server were down.
jest.mock('services/api-request/api-request', () => ({
    __esModule: true,
    default: () => Promise.reject({ message: 'Server could not be reached.', data: null, status: 400, noconnection: false, config: {} }),
}));

beforeEach(() => {
    window.localStorage.clear();
});

test('without a session, a configuration page sends the user to the login page', async () => {
    // The app uses a HashRouter, and the Dashboard looks at window.location to decide.
    window.location.hash = '#/auth/home';
    const history = createHashHistory();

    render(<App />, { history });

    await waitFor(() => expect(history.location.pathname).toEqual('/login'));
    expect(await screen.findByRole('button', { name: 'Login' })).toBeInTheDocument();
    expect(document.querySelector('input[name="username"]')).toBeInTheDocument();
    expect(document.querySelector('input[name="password"]')).toBeInTheDocument();
});

test('the login page renders when there is no session', async () => {
    window.location.hash = '#/login';
    const history = createHashHistory();

    render(<App />, { history });

    expect(await screen.findByRole('button', { name: 'Login' })).toBeInTheDocument();
    expect(history.location.pathname).toEqual('/login');
    expect(screen.getByText('Water Asset Management System')).toBeInTheDocument();
});
