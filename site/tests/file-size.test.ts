import { describe, expect, it } from "vitest";
import { fileSize } from "#lib/file-size.ts";

describe("file sizes", () => {
  it("counts 1,024 bytes to a kilobyte and 1,024 kilobytes to a megabyte", () => {
    expect(fileSize(1)).toBe("1 byte");
    expect(fileSize(860)).toBe("860 bytes");
    expect(fileSize(1024)).toBe("1 KB");
    expect(fileSize(45_300)).toBe("44 KB");
    expect(fileSize(1024 * 1024)).toBe("1.0 MB");
    expect(fileSize(1_700_000)).toBe("1.6 MB");
    expect(fileSize(42_000_000)).toBe("40 MB");
    expect(fileSize(3_186_082_179)).toBe("3.0 GB");
  });

  it("moves up a unit rather than write 1,024 of one", () => {
    expect(fileSize(1024 * 1024 - 1)).toBe("1.0 MB");
    expect(fileSize(10 * 1024 * 1024 - 1)).toBe("10 MB");
  });

  it("writes nothing for a size not known, and 0 bytes for an empty file", () => {
    expect(fileSize(null)).toBe("");
    expect(fileSize(undefined)).toBe("");
    expect(fileSize(0)).toBe("0 bytes");
  });
});
