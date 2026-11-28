import { describe, expect, it } from "vitest";

import {
  formatDate,
  formatDateTime,
  formatDayTime,
  formatDuration,
  formatInterval,
  formatLatency,
  formatMetric,
  formatNumber,
  formatPercent,
  formatPercentValue,
  formatShortDateTime,
  formatLatencyAxis,
  shortId,
} from "./format";

const NBSP = "\u00a0";

describe("formatDuration", () => {
  it("uses the DESIGN §9 duration scale", () => {
    expect(formatDuration(0)).toBe("<1 s");
    expect(formatDuration(999)).toBe("<1 s");
    expect(formatDuration(12_000)).toBe("12 s");
    expect(formatDuration(245_000)).toBe("4 min 05 s");
    expect(formatDuration(8_100_000)).toBe("2 h 15 min");
  });

  it("never renders a negative duration", () => {
    expect(formatDuration(-719_208_178)).toBe("<1 s");
    expect(formatDuration(Number.NaN)).toBe("<1 s");
  });
});

describe("es-EC number formats (DESIGN §10)", () => {
  it("formats decimals with a comma and at most two decimals", () => {
    expect(formatMetric(0.75)).toBe("0,75");
    expect(formatMetric(1.23456)).toBe("1,23");
    expect(formatMetric(2)).toBe("2");
    expect(formatNumber(1284)).toBe("1.284");
  });

  it("formats percentages with one decimal and a non-breaking space", () => {
    expect(formatPercent(0.762)).toBe(`76,2${NBSP}%`);
    expect(formatPercent(1)).toBe(`100,0${NBSP}%`);
    expect(formatPercentValue(92)).toBe(`92,0${NBSP}%`);
  });

  it("formats a 95 % confidence interval", () => {
    expect(formatInterval(0.67, 0.82)).toBe("IC 95 %: 0,67–0,82");
    expect(formatInterval(0.67, 0.82, 99)).toBe("IC 99 %: 0,67–0,82");
  });

  it("formats latencies with exactly one unit", () => {
    expect(formatLatency(420)).toBe("420 ms");
    expect(formatLatency(1_200)).toBe("1,2 s");
    expect(formatLatency(999.6)).toBe("1.000 ms");
  });
});

describe("es-EC dates (DESIGN §10)", () => {
  it("formats dates as '1 dic 2026, 09:00'", () => {
    expect(formatDateTime("2026-12-01T14:00:00Z")).toBe("1 dic 2026, 09:00");
    expect(formatDayTime("2026-12-01T14:00:00Z")).toBe("1 dic 2026, 09:00");
    expect(formatDate("1988-03-12")).toBe("12 mar 1988");
  });
});

describe("shortId", () => {
  it("keeps the first eight characters of an id", () => {
    expect(shortId("conv_01M8S5B600S6HBBX9TP2D90NAT")).toBe("conv_01M");
    expect(shortId("run_01")).toBe("run_01");
  });
});


describe("chart formatting", () => {
  it("labels history points with distinct date and time", () => {
    const first = formatShortDateTime("2026-11-23T03:28:34Z");
    const second = formatShortDateTime("2026-11-23T03:30:05Z");
    expect(first).toBe("22 nov, 22:28");
    expect(second).toBe("22 nov, 22:30");
    expect(first).not.toBe(second);
  });

  it("keeps a single millisecond unit on the latency axis", () => {
    expect(formatLatencyAxis(0)).toBe("0 ms");
    expect(formatLatencyAxis(2_500)).toBe("2.500 ms");
    expect(formatLatencyAxis(9_804.6)).toBe("9.805 ms");
  });
});
