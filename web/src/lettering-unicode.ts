/** Keep punctuation and accents that may be part of the lettering. */
export function normalizeReadText(text: string, language = "eng"): string {
  let normalized = text.replace(/[\u0000-\u0008\u000e-\u001f\u007f]/g, "").normalize("NFC").trim().replace(/\s+/gu, " ");
  if (["jpn", "chi_sim", "chi_tra"].includes(language)) {
    // OCR often inserts spaces between adjacent CJK characters. Keep Latin and Korean word spaces.
    normalized = normalized.replace(/(?<=[\p{Script=Han}\p{Script=Hiragana}\p{Script=Katakana}]) +(?=[\p{Script=Han}\p{Script=Hiragana}\p{Script=Katakana}])/gu, "");
  }
  return normalized;
}

/** Characters we can position individually without splitting combining clusters.
 * Complex scripts and decomposed sequences stay with the browser's text shaper.
 */
export function canPositionLatin(text: string): boolean {
  const punctuation = " .,!?&@#%$€£:;()/-‘’“”–—";
  // Keep common Latin ligatures with the text shaper.
  return !!text && !/f[fil]/u.test(text) && Array.from(text).every(char => punctuation.includes(char) ||
    /^[0-9]$/u.test(char) || (char.length === 1 && /^[\p{Script=Latin}]$/u.test(char)));
}
