# Legal position on font data

This document explains what PLATE's font identification features collect and
publish, and why Digital Defiance believes this is lawful in the United States.
It is the publisher's own position. It is not legal advice, and no court has
ruled on this project.

Last reviewed: 2026-12-22

## Summary

- PLATE identifies typefaces by how they look. It stores a numeric description
  of each typeface's appearance, with its name.
- Typeface designs are not subject to copyright in the United States.
- PLATE does not distribute Adobe font files or Adobe specimen images. Its
  published index does include numeric descriptions of how Adobe typefaces look,
  computed from specimen images.
- The published font model was trained on Google Fonts. It was not trained on
  Adobe specimens.

## What was collected

Digital Defiance collected the following from public pages on fonts.adobe.com:

- **Metadata:** family, style, foundry and designer names, and variable-font
  axis values.
- **Specimen images:** pictures of each style showing a sample line chosen by
  Digital Defiance, normally the alphabet and digits.

The collection was done while logged out. Digital Defiance reports that it did
not encounter or accept a click-through agreement in doing so. This is the
publisher's account of access, not a judicial determination of whether a
contract was formed.

The collector is written to check `robots.txt`, identify itself with a contact
address, limit its request rate, and stop when the site refuses access. It does
not save font files. The source is in
[`tools/font-scrape-cloud`](../tools/font-scrape-cloud).

## What is published

| Item | Published in this repository? |
|---|---|
| Font model (`web/fonts/fontid/embedder.onnx`) | Yes. Trained on Google Fonts. |
| Font index (`web/fonts/fontid/index.json`, `index.i8.bin`) | Yes. 41,326 styles: 9,122 built from Google Fonts and fonts installed on a Mac, plus 32,204 built from Adobe specimen images. For each style it holds a numeric description of how the lettering looks, stored as 8-bit numbers, with the family and style name. It holds no images and no font files. |
| Index that includes Adobe specimens | Yes, as part of the index above. The numeric descriptions were computed from specimen images collected from fonts.adobe.com. The images themselves are not published. Results for Adobe fonts link to the family's page on Adobe Fonts. |
| Adobe specimen images | No |
| Adobe metadata catalog | Not in this repository. Published on [Hugging Face](https://huggingface.co/datasets/digitaldefiance/typography-substitution-benchmark) (11,817 styles at 1.0.0-rc.2): metadata and source links only. |
| Adobe font files | Never collected as files, and not published |

The Hugging Face dataset states that it has no Adobe specimen images or font binaries. Update this table before publishing anything new.

## Why we believe this is lawful

### Typeface designs are not copyrightable

Copyright Office regulations list "typeface as typeface" among the material not
subject to copyright. [37 C.F.R. § 202.1(e)][cfr]. In *Eltra Corp. v. Ringer*,
579 F.2d 294 (4th Cir. 1978), the court upheld the refusal to register a
typeface design. [Opinion][eltra].

An index of what typefaces look like describes something copyright does not
protect.

*Limit:* font **software** can be protected by copyright, separately from the
design it draws. *Adobe Systems, Inc. v. Southern Software, Inc.*, 45 U.S.P.Q.2d
1827 (N.D. Cal. 1998). This is why PLATE does not collect or distribute Adobe
font files. Some typefaces may also be covered by design patents, and font
names may be trademarks.

### Names and other facts are not copyrightable

*Feist Publications, Inc. v. Rural Telephone Service Co.*, 499 U.S. 340 (1991),
holds that facts are not copyrightable, and that a compilation is protected only
in its original selection or arrangement. [Opinion][feist]. Family, style,
foundry and designer names are facts about typefaces.

*Limit:* an original selection or arrangement can still be protected.

### Online terms require notice and assent

*Berman v. Freedom Financial Network, LLC*, 30 F.4th 849 (9th Cir. 2022), holds
that, without actual knowledge of the terms, a website must give reasonably
conspicuous notice and the visitor must unambiguously show assent.
[Opinion][berman].

*Meta Platforms, Inc. v. Bright Data Ltd.*, No. 3:23-cv-00077-EMC (N.D. Cal.
Jan. 23, 2024), held that Meta's terms did not reach the scraping of public data
while logged out. [Summary][meta].

*Limits:* *Berman*'s notice test applies where there is no actual knowledge of
the terms. *Meta* is a district court decision that turned on the wording of
Meta's own terms. Adobe's [general terms][adobe] restrict data scraping and
machine-learning uses. Digital Defiance's position is that logged-out access to
public pages did not form an agreement to those terms.

### Public web pages and computer-access law

*hiQ Labs, Inc. v. LinkedIn Corp.*, 31 F.4th 1180 (9th Cir. 2022), addressed the
Computer Fraud and Abuse Act and reasoned that access "without authorization"
does not apply to public websites. [Opinion][hiq].

*Limits:* this was a preliminary-injunction ruling. hiQ was later found to have
breached LinkedIn's user agreement, partly through fake accounts, and the case
ended with an agreed $500,000 judgment against it. [Summary][hiq-end]. Digital
Defiance did not use accounts.

### Copyright law may override some contract claims

In *X Corp. v. Bright Data Ltd.*, No. 3:23-cv-03698-WHA (N.D. Cal. May 9, 2024),
the court dismissed scraping-based state-law claims, including breach of
contract, as preempted by the Copyright Act. [Summary][x].

*Limit:* this is a district court decision. The court later let X pursue some
claims based on access to its systems.

## Trademarks

Adobe and Adobe Fonts are trademarks of Adobe. Other font and foundry names may
be trademarks of their owners. PLATE uses these names only to identify
typefaces. PLATE is not affiliated with or endorsed by Adobe or any foundry.

## Accuracy of matches

A match is an estimate of visual similarity. It does not establish which font
was used, and it does not grant a license to any font. Users are responsible for
licensing the fonts they use.

## Contact

Rights holders can write to info@digitaldefiance.org about any material in this
project. Please name the font or file concerned and the right you hold in it.

[cfr]: https://www.copyright.gov/title37/202/37cfr202-1.html
[eltra]: https://law.resource.org/pub/us/case/reporter/F2/579/579.F2d.294.77-1188.html
[feist]: https://www.law.cornell.edu/supremecourt/text/499/340
[berman]: https://cdn.ca9.uscourts.gov/datastore/opinions/2022/04/05/20-16900.pdf
[meta]: https://www.fbm.com/alex-reese/publications/major-decision-affects-law-of-scraping-and-online-data-collection-meta-platforms-v-bright-data/
[adobe]: https://www.adobe.com/legal/terms-2.html
[hiq]: https://cdn.ca9.uscourts.gov/datastore/opinions/2022/04/18/17-16783.pdf
[hiq-end]: https://newmedialaw.proskauer.com/2022/12/08/hiq-and-linkedin-reach-proposed-settlement-in-landmark-scraping-case/
[x]: https://www.skadden.com/insights/publications/2024/05/district-court-adopts-broad-view
