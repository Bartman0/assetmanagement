/**
 * Plain-text messages from an API error body, for showing to the user.
 *
 * Handles the shapes the Django REST Framework API returns:
 * - {"error": ["..."]}: non-field errors (the API's NON_FIELD_ERRORS_KEY is "error");
 * - {"field": ["..."]}: field errors (only the message is shown, as before);
 * - {"detail": "..."} and {"message": "..."};
 * - a plain string, or a list of any of these.
 *
 * An HTML page (e.g. a proxy's error page) is not a message and is skipped.
 */
export function apiErrorMessages(data: unknown): string[] {
    const messages: string[] = [];
    collect(data, messages);
    return messages.filter((message, index) => messages.indexOf(message) === index);
}

/**
 * The messages of an API error body joined into one line, or the fallback when there are none.
 */
export function apiErrorMessage(data: unknown, fallback = ""): string {
    const messages = apiErrorMessages(data);
    return messages.length ? messages.join(" ") : fallback;
}

// Keys whose messages come first, in this order; other (field) keys follow.
const PREFERRED_KEYS = ["error", "non_field_errors", "detail", "message"];

function collect(data: unknown, messages: string[]) {
    if (data === null || data === undefined) {
        return;
    }
    if (typeof data === "string") {
        const text = data.trim();
        if (text && !text.startsWith("<")) {
            messages.push(text);
        }
        return;
    }
    if (typeof data === "number") {
        messages.push(String(data));
        return;
    }
    if (Array.isArray(data)) {
        data.forEach((item) => collect(item, messages));
        return;
    }
    if (typeof data === "object") {
        const body = data as { [key: string]: unknown };
        const keys = Object.keys(body);
        const ordered = PREFERRED_KEYS.filter((key) => keys.indexOf(key) > -1).concat(
            keys.filter((key) => PREFERRED_KEYS.indexOf(key) === -1)
        );
        ordered.forEach((key) => collect(body[key], messages));
    }
}
