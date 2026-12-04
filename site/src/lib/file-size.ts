/**
 * How the site writes a file's size, everywhere it shows one: "860 bytes", "45 KB", "3.1 MB", "12 MB",
 * "1.9 GB". A kilobyte is 1,024 bytes and a megabyte 1,024 kilobytes (Trevor chose this on Dec. 3, 2026,
 * so a size reads the same on the copies' pages, search, offline saving and uploads). Under 10 a size
 * keeps one decimal; from 10 up it is a whole number. No size known (null or undefined) is an empty string.
 */
const kilobyte = 1024;
const units = ["KB", "MB", "GB", "TB"] as const;

export function fileSize(bytes: number | null | undefined): string {
  if (
    bytes === null ||
    bytes === undefined ||
    !Number.isFinite(bytes) ||
    bytes < 0
  )
    return "";
  if (bytes < kilobyte)
    return bytes === 1 ? "1 byte" : `${bytes.toLocaleString("en-US")} bytes`;
  let value = bytes / kilobyte;
  let unit = 0;
  // Move up while the rounded number would reach 1,024 of this unit.
  while (unit < units.length - 1 && Math.round(value) >= kilobyte) {
    value /= kilobyte;
    unit += 1;
  }
  const shown =
    unit === 0
      ? String(Math.max(1, Math.round(value)))
      : value < 9.95
        ? value.toFixed(1)
        : Math.round(value).toLocaleString("en-US");
  return `${shown} ${units[unit]}`;
}
