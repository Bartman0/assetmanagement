import React from 'react';
import { render, screen, waitFor } from './utils/tests/test-wrapper-render';

import App from './App';

// No backend in this test: every API call fails as if the server were down.
vi.mock('services/api-request/api-request', () => ({
    default: () => Promise.reject({ message: 'Server could not be reached.', data: null, status: 400, noconnection: false, config: {} }),
}));

/** A stored login as the app keeps it (services/jwt-token); only the token's shape is checked. */
function logIn() {
    window.localStorage.setItem(btoa(btoa('access_token')), JSON.stringify({
        id: 2,
        username: 'admin_en',
        name: 'Admin en',
        tokens: { access: 'test.access.token', refresh: 'test.refresh.token' },
        slug: 'contract-en',
    }));
}

beforeEach(() => {
    window.localStorage.clear();
});

test('without a session, a configuration page sends the user to the login page', async () => {
    render(<App />, { route: '/auth/home' });

    await waitFor(() => expect(window.location.hash).toEqual('#/login'));
    expect(await screen.findByRole('button', { name: 'Login' })).toBeInTheDocument();
    expect(document.querySelector('input[name="username"]')).toBeInTheDocument();
    expect(document.querySelector('input[name="password"]')).toBeInTheDocument();
});

test('the login page renders when there is no session', async () => {
    render(<App />, { route: '/login' });

    expect(await screen.findByRole('button', { name: 'Login' })).toBeInTheDocument();
    expect(window.location.hash).toEqual('#/login');
    expect(screen.getByText('Water Asset Management System')).toBeInTheDocument();
});

test('the page title says which part of the app this is', async () => {
    render(<App />, { route: '/scheme/contract-en/home' });

    await waitFor(() => expect(document.title).toBe('AMS | Dashboard'));
});

test('without a session, "/" is the not-found page inside the menu', async () => {
    render(<App />, { route: '/' });

    expect(await screen.findByText('Oops! Page not found')).toBeInTheDocument();
    expect(document.querySelector('aside.sidebar')).toBeInTheDocument();
    expect(window.location.hash).toEqual('#/');
});

test('the old tap details address /auth/taps?device=<id> moves to /auth/taps/<id>', async () => {
    logIn();
    render(<App />, { route: '/auth/taps?device=00000000-0000-0000-0000-000000000102' });

    await waitFor(() => expect(window.location.hash).toEqual('#/auth/taps/00000000-0000-0000-0000-000000000102'));
    await waitFor(() => expect(document.querySelector('.taps-page')).toBeInTheDocument());
});

test('a tap details address opens the taps page', async () => {
    logIn();
    render(<App />, { route: '/auth/taps/00000000-0000-0000-0000-000000000102' });

    await waitFor(() => expect(document.querySelector('.taps-page')).toBeInTheDocument());
    expect(window.location.hash).toEqual('#/auth/taps/00000000-0000-0000-0000-000000000102');
});
