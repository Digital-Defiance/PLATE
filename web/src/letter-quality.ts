/** Conservative defaults for replacing outlines with a fitted text run. */
export function assessTextFit(score: number, ocrConfidence: number, outlines: number, words: string) {
  const characters = Array.from(words.replace(/\s/g, "")).length;
  const reasons: string[] = [];
  if (!Number.isFinite(score) || score < .8) reasons.push("low ink overlap");
  if (!Number.isFinite(ocrConfidence) || ocrConfidence < 80) reasons.push("uncertain text");
  if (!characters || outlines < Math.ceil(characters * .6) || outlines > characters * 4) {
    reasons.push("uncertain outline selection");
  }
  return { eligible: reasons.length === 0, reasons };
}

/** SVG dx values are cumulative. Move one character without moving its neighbours. */
export function shiftCharacter(words: string, spacing: string, index: number, amount: number) {
  const count = Array.from(words).length;
  if (!Number.isInteger(index) || index < 0 || index >= count || !Number.isFinite(amount)) return spacing;
  const values = spacing.trim() ? spacing.trim().split(/[ ,]+/).map(Number) : [];
  if (values.some(value => !Number.isFinite(value))) return spacing;
  const offsets = Array.from({ length: count }, (_, i) => values[i] ?? 0);
  offsets[index] = offsets[index]! + amount;
  if (index + 1 < count) offsets[index + 1] = offsets[index + 1]! - amount;
  return offsets.map(value => String(Math.round(value * 100) / 100)).join(", ");
}
