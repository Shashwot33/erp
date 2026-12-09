export function formatNpr(paisa: string, language: string): string {
  const amount = BigInt(paisa);
  const absolute = amount < 0n ? -amount : amount;
  const integers = new Intl.NumberFormat(language);
  const decimals = new Intl.NumberFormat(language, { minimumIntegerDigits: 2 });
  return `Rs. ${amount < 0n ? "-" : ""}${integers.format(absolute / 100n)}.${decimals.format(absolute % 100n)}`;
}
