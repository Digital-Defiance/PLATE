export const OCR_LANGUAGES = {
  eng: "English",
  fra: "French",
  spa: "Spanish",
  deu: "German",
  pol: "Polish",
  tur: "Turkish",
  vie: "Vietnamese",
  ell: "Greek",
  rus: "Russian",
  ukr: "Ukrainian",
  ara: "Arabic",
  heb: "Hebrew",
  hin: "Hindi",
  jpn: "Japanese",
  kor: "Korean",
  chi_sim: "Chinese (Simplified)",
  chi_tra: "Chinese (Traditional)",
} as const;

export type OcrLanguage = keyof typeof OCR_LANGUAGES;
export type OcrLanguageChoice = OcrLanguage | "auto";

const localeLanguages: Record<string, OcrLanguage> = {
  en: "eng", fr: "fra", es: "spa", de: "deu", pl: "pol", tr: "tur", vi: "vie",
  el: "ell", ru: "rus", uk: "ukr", ar: "ara", he: "heb", iw: "heb", hi: "hin",
  ja: "jpn", ko: "kor", zh: "chi_sim",
};

export function isOcrLanguageChoice(value: string): value is OcrLanguageChoice {
  return value === "auto" || Object.hasOwn(OCR_LANGUAGES, value);
}

/** Use the first supported browser language for automatic selection. */
export function resolveOcrLanguage(choice: OcrLanguageChoice, locales: readonly string[]): OcrLanguage {
  if (choice !== "auto") return choice;
  for (const locale of locales) {
    if (/^zh[-_](?:hant|tw|hk|mo)(?:[-_]|$)/i.test(locale)) return "chi_tra";
    const language = localeLanguages[locale.toLowerCase().split(/[-_]/)[0]!];
    if (language) return language;
  }
  return "eng";
}

/** Diacritics are hints only. Several languages share the same letters. */
export function suggestOcrLanguage(text: string, current: OcrLanguage): OcrLanguage | null {
  // Script hints remain suggestions because scripts can serve several languages.
  const scripts: [RegExp, OcrLanguage][] = [
    [/[\p{Script=Hiragana}\p{Script=Katakana}]/u, "jpn"],
    [/\p{Script=Hangul}/u, "kor"], [/\p{Script=Arabic}/u, "ara"],
    [/\p{Script=Hebrew}/u, "heb"], [/\p{Script=Devanagari}/u, "hin"],
    [/\p{Script=Greek}/u, "ell"], [/\p{Script=Cyrillic}/u, "rus"], [/\p{Script=Han}/u, "chi_sim"],
  ];
  const hint = scripts.find(([pattern]) => pattern.test(text));
  if (hint) {
    if (hint[1] === "rus" && current === "ukr" || hint[1] === "chi_sim" && (current === "chi_tra" || current === "jpn")) return null;
    return hint[1] === current ? null : hint[1];
  }
  const hints: Partial<Record<OcrLanguage, RegExp>> = {
    fra: /[œæçàâêëîïôûùÿ]/giu,
    spa: /[ñ¿¡]/giu,
    deu: /[ßäöü]/giu,
    pol: /[ąćęłńśźż]/giu,
    tur: /[ıİğş]/gu,
    vie: /[ăđơưạảấầẩẫậắằẳẵặẹẻẽếềểễệỉĩịọỏốồổỗộớờởỡợụủứừửữựỳỵỷỹ]/giu,
  };
  // English OCR sometimes drops accents. These distinctive words can still
  // provide a hint after that loss. Suggestions always require user review.
  const words: Partial<Record<OcrLanguage, Set<string>>> = {
    fra: new Set(["ecole", "francais", "francaise", "bibliotheque", "recherche"]),
    spa: new Set(["informacion", "votacion", "espanol", "espanola", "biblioteca", "investigacion"]),
    deu: new Set(["strasse", "forschung", "bibliothek", "deutsch", "wissenschaft"]),
    pol: new Set(["biblioteka", "polski", "polska", "nauka", "badania"]),
    tur: new Set(["kutuphane", "turkce", "arastirma", "secim"]),
    vie: new Set(["truong", "nghien", "tieng", "thuviensach"]),
  };
  const tokens = text.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase()
    .replaceAll("ß", "ss").replaceAll("ł", "l").replaceAll("ı", "i").replaceAll("đ", "d")
    .match(/\p{L}+/gu) ?? [];
  const scores = Object.entries(hints).map(([language, pattern]) => ({
    language: language as OcrLanguage, score: (text.normalize("NFC").match(pattern) ?? []).length +
      2 * tokens.filter(token => words[language as OcrLanguage]?.has(token)).length,
  })).sort((a, b) => b.score - a.score);
  const first = scores[0];
  if (!first || !first.score || first.language === current || first.score === scores[1]?.score) return null;
  return first.language;
}
