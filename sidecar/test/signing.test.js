import { describe, expect, it } from "vitest";

import {
  canonicalString,
  sha256Hex,
  sign,
  signHeaders,
  verifySignature,
} from "../src/signing.js";
import { readContract } from "./helpers.js";

const VECTORS = await readContract("signing-vectors.json");

describe("signing contract", () => {
  it("signs the three shared vectors byte for byte", () => {
    for (const vector of VECTORS.vectors) {
      expect(sha256Hex(vector.body)).toBe(vector.body_sha256);
      expect(
        sign(VECTORS.secret, vector.method, vector.path, vector.body, vector.timestamp),
      ).toBe(vector.signature);
    }
  });

  it("builds the canonical string exactly as documented", () => {
    expect(canonicalString("GET", "/v1/status", "", 1_700_000_000)).toBe(
      "v1\n1700000000\nGET\n/v1/status\n" +
        "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
    );
  });

  it("verifies a valid v1 header within the freshness window", () => {
    for (const vector of VECTORS.vectors) {
      expect(
        verifySignature(
          VECTORS.secret,
          vector.method,
          vector.path,
          vector.body,
          vector.timestamp,
          `v1=${vector.signature}`,
          vector.timestamp + 300,
        ),
      ).toBe(true);
    }
  });

  it("rejects tampered bodies, wrong secrets and malformed headers", () => {
    const vector = VECTORS.vectors[1];
    expect(
      verifySignature(
        VECTORS.secret,
        vector.method,
        vector.path,
        "{}",
        vector.timestamp,
        `v1=${vector.signature}`,
        vector.timestamp,
      ),
    ).toBe(false);
    expect(
      verifySignature(
        "other-secret",
        vector.method,
        vector.path,
        vector.body,
        vector.timestamp,
        `v1=${vector.signature}`,
        vector.timestamp,
      ),
    ).toBe(false);
    expect(
      verifySignature(
        VECTORS.secret,
        vector.method,
        vector.path,
        vector.body,
        vector.timestamp,
        "not-a-signature",
        vector.timestamp,
      ),
    ).toBe(false);
  });

  it("rejects timestamps older or newer than 300 seconds", () => {
    const vector = VECTORS.vectors[0];
    const signature = `v1=${vector.signature}`;
    expect(
      verifySignature(
        VECTORS.secret,
        vector.method,
        vector.path,
        vector.body,
        vector.timestamp,
        signature,
        vector.timestamp - 301,
      ),
    ).toBe(false);
    expect(
      verifySignature(
        VECTORS.secret,
        vector.method,
        vector.path,
        vector.body,
        vector.timestamp,
        signature,
        vector.timestamp + 301,
      ),
    ).toBe(false);
  });

  it("returns the exact x-clinic headers for outbound requests", () => {
    const vector = VECTORS.vectors[0];
    const headers = signHeaders(
      VECTORS.secret,
      vector.method,
      vector.path,
      vector.body,
      vector.timestamp,
    );
    expect(headers["X-Clinic-Timestamp"]).toBe(String(vector.timestamp));
    expect(headers["X-Clinic-Signature"]).toBe(`v1=${vector.signature}`);
  });
});
