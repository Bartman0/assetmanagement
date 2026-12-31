// Stands in for Node's "process" module in the browser (vite.config.mts, resolve.alias).
// simple-react-lightbox imports "process" and reads process.env.NODE_ENV. webpack 4 (Create
// React App) supplied a browser "process" with an empty env; Vite supplies none, and the
// library then fails on load. Remove this with simple-react-lightbox (step 4 of the plan).
const process = { env: {} as Record<string, string | undefined> };

export default process;
