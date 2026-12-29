/**
 * Minimal, zero-dependency PKZIP archive writer (STORE method 0, UTF-8 names,
 * IEEE 802.3 CRC-32). Ideal for bundling already-compressed PNGs alongside
 * compact SVG / manifest / HTML snippet files completely client-side.
 */

export interface ZipEntry {
  /** Forward-slash relative path inside the archive, e.g. "favicon-32x32.png". */
  name: string;
  /** Raw file payload bytes. */
  data: Uint8Array;
}

const CRC_TABLE = (() => {
  const table = new Uint32Array(256);
  for (let n = 0; n < 256; n++) {
    let c = n;
    for (let k = 0; k < 8; k++) {
      c = (c & 1) !== 0 ? 0xedb88320 ^ (c >>> 1) : c >>> 1;
    }
    table[n] = c >>> 0;
  }
  return table;
})();

export function utf8Bytes(text: string): Uint8Array {
  return new TextEncoder().encode(text);
}

export function crc32(data: Uint8Array): number {
  let c = 0xffffffff;
  for (let i = 0; i < data.length; i++) {
    c = CRC_TABLE[(c ^ data[i]!) & 0xff]! ^ (c >>> 8);
  }
  return (c ^ 0xffffffff) >>> 0;
}

/** Build a standard `.zip` archive in memory from `entries`. */
export function buildZip(entries: readonly ZipEntry[], now = new Date()): Uint8Array {
  const yr = Math.max(1980, Math.min(2107, now.getFullYear()));
  const dosDate = ((yr - 1980) << 9) | ((now.getMonth() + 1) << 5) | now.getDate();
  const dosTime = (now.getHours() << 11) | (now.getMinutes() << 5) | (now.getSeconds() >> 1);

  const prepared = entries.map((e) => {
    const cleanName = e.name.replace(/^\/+/, "").replace(/\\/g, "/").trim();
    if (!cleanName) {
      throw new Error("ZIP entry name must be non-empty.");
    }
    const nameBytes = utf8Bytes(cleanName);
    return {
      nameBytes,
      data: e.data,
      crc: crc32(e.data),
      localOffset: 0,
    };
  });

  let localTotal = 0;
  let centralTotal = 0;
  for (const p of prepared) {
    p.localOffset = localTotal;
    localTotal += 30 + p.nameBytes.length + p.data.length;
    centralTotal += 46 + p.nameBytes.length;
  }

  const out = new Uint8Array(localTotal + centralTotal + 22);
  const view = new DataView(out.buffer);
  let pos = 0;

  // 1. Local file headers + file payloads
  for (const p of prepared) {
    view.setUint32(pos, 0x04034b50, true); // Local file header signature
    view.setUint16(pos + 4, 20, true);     // Version needed to extract (2.0)
    view.setUint16(pos + 6, 0x0800, true); // General purpose bit flag: UTF-8 filename
    view.setUint16(pos + 8, 0, true);      // Compression method: 0 (STORE)
    view.setUint16(pos + 10, dosTime, true);
    view.setUint16(pos + 12, dosDate, true);
    view.setUint32(pos + 14, p.crc, true);
    view.setUint32(pos + 18, p.data.length, true);
    view.setUint32(pos + 22, p.data.length, true);
    view.setUint16(pos + 26, p.nameBytes.length, true);
    view.setUint16(pos + 28, 0, true);     // Extra field length
    out.set(p.nameBytes, pos + 30);
    out.set(p.data, pos + 30 + p.nameBytes.length);
    pos += 30 + p.nameBytes.length + p.data.length;
  }

  const centralStart = pos;

  // 2. Central directory headers
  for (const p of prepared) {
    view.setUint32(pos, 0x02014b50, true); // Central directory signature
    view.setUint16(pos + 4, 20, true);     // Version made by
    view.setUint16(pos + 6, 20, true);     // Version needed
    view.setUint16(pos + 8, 0x0800, true); // UTF-8 flag
    view.setUint16(pos + 10, 0, true);     // STORE
    view.setUint16(pos + 12, dosTime, true);
    view.setUint16(pos + 14, dosDate, true);
    view.setUint32(pos + 16, p.crc, true);
    view.setUint32(pos + 20, p.data.length, true);
    view.setUint32(pos + 24, p.data.length, true);
    view.setUint16(pos + 28, p.nameBytes.length, true);
    view.setUint16(pos + 30, 0, true);     // Extra length
    view.setUint16(pos + 32, 0, true);     // Comment length
    view.setUint16(pos + 34, 0, true);     // Disk number start
    view.setUint16(pos + 36, 0, true);     // Internal attrs
    view.setUint32(pos + 38, 0, true);     // External attrs
    view.setUint32(pos + 42, p.localOffset, true);
    out.set(p.nameBytes, pos + 46);
    pos += 46 + p.nameBytes.length;
  }

  // 3. End of central directory record (EOCD)
  view.setUint32(pos, 0x06054b50, true);
  view.setUint16(pos + 4, 0, true);
  view.setUint16(pos + 6, 0, true);
  view.setUint16(pos + 8, prepared.length, true);
  view.setUint16(pos + 10, prepared.length, true);
  view.setUint32(pos + 12, centralTotal, true);
  view.setUint32(pos + 16, centralStart, true);
  view.setUint16(pos + 20, 0, true);

  return out;
}
