export const referenceGroups = ["greek", "cyrillic", "arabic", "hebrew", "devanagari", "japanese", "korean", "chinese"] as const;
export type ReferenceGroup = typeof referenceGroups[number];
/** Select a reference script from the corrected text. Mixed scripts use the general index. */
export function referenceGroup(text: string, language?: string): ReferenceGroup | null {
  const found = new Set<string>();
  for (const char of text.normalize("NFC")) {
    if (!/\p{L}/u.test(char)) continue;
    const group = /\p{Script=Greek}/u.test(char) ? "greek" :
      /\p{Script=Cyrillic}/u.test(char) ? "cyrillic" :
      /\p{Script=Arabic}/u.test(char) ? "arabic" :
      /\p{Script=Hebrew}/u.test(char) ? "hebrew" :
      /\p{Script=Devanagari}/u.test(char) ? "devanagari" :
      /[\p{Script=Hiragana}\p{Script=Katakana}]/u.test(char) ? "kana" :
      /\p{Script=Hangul}/u.test(char) ? "hangul" :
      /\p{Script=Han}/u.test(char) ? "han" : "other";
    found.add(group);
  }
  if (found.has("kana") && [...found].every(s => s === "kana" || s === "han")) return "japanese";
  if (found.has("hangul") && [...found].every(s => s === "hangul" || s === "han")) return "korean";
  if (found.size !== 1) return null;
  const only = [...found][0];
  if (only === "han") return language === "jpn" ? "japanese" : language === "kor" ? "korean" : "chinese";
  return referenceGroups.find(g => g === only) ?? null;
}

