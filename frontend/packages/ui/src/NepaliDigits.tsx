import * as React from "react";

const digits = "०१२३४५६७८९";

export function toNepaliDigits(value: number | string): string {
  return String(value).replace(/[0-9]/g, (digit) => digits[Number(digit)]);
}

export function NepaliDigits({ value }: { value: number | string }) {
  return <span lang="ne">{toNepaliDigits(value)}</span>;
}
