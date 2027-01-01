import Axios, { AxiosError, InternalAxiosRequestConfig } from 'axios';

import initApiRequest from './api-request';

// Callers compare the status of a failed request with 400 (Dashboard, ComponentLogs), so every
// failure must still come back as 400, as with axios 0.21, whatever code axios 1 sets.
const apiDetails = { actionName: 'TEST', controllerName: 'api/v1/test', requestMethod: 'GET' } as any;

function failWith(makeError: (config: InternalAxiosRequestConfig) => AxiosError) {
    Axios.defaults.adapter = (config) => Promise.reject(makeError(config));
}

afterEach(() => {
    delete (Axios.defaults as any).adapter;
});

test('an HTTP error gives status 400 and the server\'s answer', async () => {
    failWith((config) => new AxiosError('Request failed with status code 404', AxiosError.ERR_BAD_REQUEST, config, {}, {
        status: 404, statusText: 'Not Found', data: { detail: 'Not found.' }, headers: {}, config,
    }));

    await expect(initApiRequest(apiDetails, undefined, 'GET')).rejects.toMatchObject({
        status: 400, data: { detail: 'Not found.' }, noconnection: false,
    });
});

test('a server error gives status 400 too', async () => {
    failWith((config) => new AxiosError('Request failed with status code 500', AxiosError.ERR_BAD_RESPONSE, config, {}, {
        status: 500, statusText: 'Server Error', data: 'boom', headers: {}, config,
    }));

    await expect(initApiRequest(apiDetails, undefined, 'GET')).rejects.toMatchObject({ status: 400, data: 'boom' });
});

test('no answer at all gives status 400 and noconnection', async () => {
    failWith((config) => new AxiosError('Network Error', AxiosError.ERR_NETWORK, config, {}));

    await expect(initApiRequest(apiDetails, undefined, 'GET')).rejects.toMatchObject({
        status: 400, noconnection: true, message: 'Server could not be reached.',
    });
});

test('a timeout keeps its code', async () => {
    failWith((config) => new AxiosError('timeout of 180000ms exceeded', AxiosError.ECONNABORTED, config, {}));

    await expect(initApiRequest(apiDetails, undefined, 'GET')).rejects.toMatchObject({ status: 'ECONNABORTED' });
});
