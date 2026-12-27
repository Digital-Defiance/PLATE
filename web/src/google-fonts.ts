import type { FontChoice } from "./text-fit.js";

const loaded = new Map<string, Promise<void>>();

export interface GoogleFaceRequest extends FontChoice {
  /** Optional variable weight range (e.g. ``[300, 700]``) so continuous ``wght`` axes render accurately. */
  weightRange?: [number, number];
}

export function googleCssUrl(face: GoogleFaceRequest): string {
  const italic = face.style === "italic" ? 1 : 0;
  const family = encodeURIComponent(face.family).replaceAll("%20", "+");
  if (face.weightRange && face.weightRange[0] < face.weightRange[1]) {
    const lo = Math.round(face.weightRange[0]);
    const hi = Math.round(face.weightRange[1]);
    return `https://fonts.googleapis.com/css2?family=${family}:ital,wght@${italic},${lo}..${hi}&display=swap`;
  }
  return `https://fonts.googleapis.com/css2?family=${family}:ital,wght@${italic},${face.weight}&display=swap`;
}

export function loadGoogleFace(face: GoogleFaceRequest): Promise<void> {
  const rangeKey = face.weightRange ? `|${face.weightRange[0]}..${face.weightRange[1]}` : "";
  const key = `${face.family}|${face.weight}|${face.style ?? "normal"}${rangeKey}`;
  let promise = loaded.get(key);
  if (!promise) {
    promise = (async () => {
      const italic = face.style === "italic" ? 1 : 0;
      const loadLink = (href: string) => {
        const link = document.createElement("link");
        link.rel = "stylesheet";
        link.href = href;
        return new Promise<void>((resolve, reject) => {
          const fail = () => { clearTimeout(timer); link.remove(); reject(new Error(`Could not load ${face.family}.`)); };
          const timer = setTimeout(fail, 10000);
          link.onload = () => { clearTimeout(timer); resolve(); };
          link.onerror = fail;
          document.head.append(link);
        });
      };
      try {
        await loadLink(googleCssUrl(face));
      } catch (err) {
        if (!face.weightRange) throw err;
        // Fall back to static discrete weight if Google rejects the requested range.
        await loadLink(googleCssUrl({ family: face.family, weight: face.weight, style: face.style ?? "normal" }));
      }
      await document.fonts.load(`${italic ? "italic " : ""}${face.weight} 48px "${face.family.replaceAll('"', "")}"`);
    })().catch(error => { loaded.delete(key); throw error; });
    loaded.set(key, promise);
  }
  return promise;
}

const base64 = (buffer: ArrayBuffer) => {
  const bytes = new Uint8Array(buffer);
  let binary = "";
  for (let i = 0; i < bytes.length; i += 0x8000) binary += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
  return btoa(binary);
};

function inRange(code: number, ranges: string) {
  return ranges.split(",").some(part => {
    const [lo, hi] = part.trim().replace(/^U\+/i, "").split("-");
    const a = parseInt(lo!.replace(/\?/g, "0"), 16), b = hi ? parseInt(hi, 16) : parseInt(lo!.replace(/\?/g, "F"), 16);
    return code >= a && code <= b;
  });
}

/**
 * @font-face rules for a Google font with the font files inlined, limited to the
 * character subsets `text` uses. An SVG drawn as an image (for PNG export) can't
 * use fonts the page loaded, so they have to travel inside it.
 */
export async function inlineGoogleFace(face: GoogleFaceRequest, text: string): Promise<string> {
  let response = await fetch(googleCssUrl(face));
  if (!response.ok && face.weightRange) {
    response = await fetch(googleCssUrl({ family: face.family, weight: face.weight, style: face.style ?? "normal" }));
  }
  if (!response.ok) throw new Error(`Could not fetch ${face.family}.`);
  const css = await response.text();
  const codes = Array.from(text, ch => ch.codePointAt(0)!);
  const rules: string[] = [];
  for (const block of css.match(/@font-face\s*\{[^}]*\}/g) ?? []) {
    const range = /unicode-range:\s*([^;]+);/.exec(block)?.[1];
    if (range && !codes.some(code => inRange(code, range))) continue;
    const url = /url\((https:[^)]+)\)/.exec(block)?.[1];
    if (!url) continue;
    const file = await fetch(url);
    if (!file.ok) continue;
    rules.push(block.replace(/src:[^;]+;/, `src: url(data:font/woff2;base64,${base64(await file.arrayBuffer())}) format("woff2");`));
  }
  return rules.join("\n");
}
