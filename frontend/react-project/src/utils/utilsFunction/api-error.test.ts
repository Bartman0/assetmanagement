import { apiErrorMessage, apiErrorMessages } from "./api-error";

describe("apiErrorMessages", () => {
    it("gives the plain text of {error: [...]}, without brackets or quotes", () => {
        const body = { error: ["The supply on 2026-12-29 is measured by TokenTap and can't be changed by hand."] };
        expect(apiErrorMessages(body)).toEqual([
            "The supply on 2026-12-29 is measured by TokenTap and can't be changed by hand.",
        ]);
        expect(apiErrorMessage(body)).toBe(
            "The supply on 2026-12-29 is measured by TokenTap and can't be changed by hand."
        );
    });

    it("handles field errors, detail, message and plain strings", () => {
        expect(apiErrorMessages({ total_supply: ["A valid number is required."] })).toEqual([
            "A valid number is required.",
        ]);
        expect(apiErrorMessages({ detail: "Not found." })).toEqual(["Not found."]);
        expect(apiErrorMessages({ message: "Saved" })).toEqual(["Saved"]);
        expect(apiErrorMessages("Bad request")).toEqual(["Bad request"]);
        expect(apiErrorMessages({ date_from: "Use YYYY-MM-DD." })).toEqual(["Use YYYY-MM-DD."]);
    });

    it("puts non-field errors first and drops duplicates", () => {
        const body = { total_supply: ["Too big."], error: ["Measured by TokenTap.", "Measured by TokenTap."] };
        expect(apiErrorMessages(body)).toEqual(["Measured by TokenTap.", "Too big."]);
        expect(apiErrorMessage(body)).toBe("Measured by TokenTap. Too big.");
    });

    it("gives the fallback for empty bodies and HTML pages", () => {
        expect(apiErrorMessages(null)).toEqual([]);
        expect(apiErrorMessages(undefined)).toEqual([]);
        expect(apiErrorMessages({})).toEqual([]);
        expect(apiErrorMessage("<html><body>502 Bad Gateway</body></html>", "Something went wrong")).toBe(
            "Something went wrong"
        );
        expect(apiErrorMessage(null, "Something went wrong")).toBe("Something went wrong");
    });
});
