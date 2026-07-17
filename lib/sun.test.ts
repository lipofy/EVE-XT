import { describe, expect, it } from "vitest";
import { terraceSunWindow } from "./sun";

// Augustiner-Keller Biergarten, terrace opens ~southwest
const AUGUSTINER = {
  lat: 48.1436,
  lng: 11.5518,
  has_terrace: true,
  terrace_azimuth: 225,
  terrace_horizon_elevation: 5,
};

describe("terraceSunWindow", () => {
  it("July afternoon: terrace is in the sun with hours remaining", () => {
    const now = new Date("2026-07-17T15:00:00+02:00");
    const sun = terraceSunWindow(AUGUSTINER, now);
    expect(sun.hasTerraceData).toBe(true);
    expect(sun.inSunNow).toBe(true);
    expect(sun.sunUntil).not.toBeNull();
    expect(sun.sunUntil!.getTime()).toBeGreaterThan(now.getTime() + 60 * 60_000);
    expect(sun.label).toMatch(/Sonne/);
  });

  it("late night: no sun", () => {
    const sun = terraceSunWindow(AUGUSTINER, new Date("2026-07-17T22:30:00+02:00"));
    expect(sun.inSunNow).toBe(false);
    expect(sun.label).toBe("Sonne ist untergegangen");
  });

  it("north-facing terrace in winter noon: shade", () => {
    const sun = terraceSunWindow(
      { ...AUGUSTINER, terrace_azimuth: 0, terrace_horizon_elevation: 15 },
      new Date("2026-01-15T12:00:00+01:00")
    );
    expect(sun.inSunNow).toBe(false);
  });

  it("no terrace data: falls back to sunset info", () => {
    const sun = terraceSunWindow(
      { ...AUGUSTINER, terrace_azimuth: null },
      new Date("2026-07-17T15:00:00+02:00")
    );
    expect(sun.hasTerraceData).toBe(false);
    expect(sun.label).toMatch(/Sonnenuntergang/);
  });

  it("morning on a west terrace: sun announced for later", () => {
    const sun = terraceSunWindow(
      { ...AUGUSTINER, terrace_azimuth: 270 },
      new Date("2026-07-17T08:00:00+02:00")
    );
    expect(sun.inSunNow).toBe(false);
    expect(sun.label).toMatch(/Sonne ab ca\.|im Schatten/);
  });
});
