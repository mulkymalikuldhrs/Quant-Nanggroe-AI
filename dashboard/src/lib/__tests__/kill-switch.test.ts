import { describe, expect, it } from "vitest";

import { readKillSwitchState } from "@/lib/kill-switch";

const inactive = JSON.stringify({
  version: 2,
  global: { status: "inactive", current_level: "none" },
  accounts: {},
});

describe("readKillSwitchState", () => {
  it("reads the live v2 schema where status is nested under global", () => {
    expect(readKillSwitchState(inactive)).toEqual({
      active: false,
      state_file_readable: true,
    });
  });

  it("reports an active v2 switch as active", () => {
    const raw = JSON.stringify({ version: 2, global: { status: "active" } });
    expect(readKillSwitchState(raw)).toEqual({
      active: true,
      state_file_readable: true,
    });
  });

  it("still accepts the legacy top-level status", () => {
    expect(readKillSwitchState(JSON.stringify({ status: "active" }))).toEqual({
      active: true,
      state_file_readable: true,
    });
  });

  it("treats missing, unparseable, or status-less files as unknown, never inactive", () => {
    for (const raw of [null, "", "{", "{}", JSON.stringify({ global: {} })]) {
      expect(readKillSwitchState(raw)).toEqual({
        active: null,
        state_file_readable: false,
      });
    }
  });
});
