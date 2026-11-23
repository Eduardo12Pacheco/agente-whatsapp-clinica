import { describe, expect, it } from "vitest";

import {
  HOUR_HEIGHT,
  addDays,
  blockGeometry,
  clinicDateKey,
  closingHour,
  laneLayout,
  mondayOf,
  weekDates,
  weekdayIndex,
} from "./weekMath";

describe("weekMath", () => {
  it("anchors weeks on Monday in clinic-local time", () => {
    expect(mondayOf("2026-12-02T10:00:00-05:00")).toBe("2026-11-30");
    expect(mondayOf("2026-11-30T00:00:00-05:00")).toBe("2026-11-30");
    expect(mondayOf("2026-12-06T23:59:00-05:00")).toBe("2026-11-30");
    expect(addDays("2026-11-30", 6)).toBe("2026-12-06");
    expect(weekDates("2026-11-30")).toEqual([
      "2026-11-30",
      "2026-12-01",
      "2026-12-02",
      "2026-12-03",
      "2026-12-04",
      "2026-12-05",
    ]);
    expect(clinicDateKey("2026-12-01T23:30:00-05:00")).toBe("2026-12-01");
    expect(weekdayIndex("2026-12-02")).toBe(2);
  });

  it("positions a 10:00 appointment 144 px from the 08:00 line", () => {
    expect(blockGeometry("2026-12-02T10:00:00-05:00", "2026-12-02T10:45:00-05:00")).toEqual({
      top: 144,
      height: 54,
    });
    expect(HOUR_HEIGHT).toBe(72);
  });

  it("uses Saturday closing and hides Sunday", () => {
    expect(closingHour(0)).toBe(19);
    expect(closingHour(5)).toBe(13);
    expect(closingHour(6)).toBe(0);
  });

  it("lays overlapping blocks side by side and leaves single blocks full width", () => {
    const single = laneLayout([
      { id: "a", startAt: "2026-12-02T10:00:00-05:00", endAt: "2026-12-02T10:45:00-05:00" },
    ]);
    expect(single.a).toEqual({ lane: 0, lanes: 1 });

    const overlapping = laneLayout([
      { id: "a", startAt: "2026-12-02T10:00:00-05:00", endAt: "2026-12-02T11:00:00-05:00" },
      { id: "b", startAt: "2026-12-02T10:30:00-05:00", endAt: "2026-12-02T11:30:00-05:00" },
    ]);
    expect(overlapping.a?.lanes).toBe(2);
    expect(overlapping.b?.lanes).toBe(2);
    expect(new Set([overlapping.a?.lane, overlapping.b?.lane]).size).toBe(2);
  });
});
