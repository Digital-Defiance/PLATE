"""Author the owner-requested clean pencil/chain reconstruction.

Geometry is independently redrawn from the source, not extracted from PLATE output.
Gradient stops are median samples of the original JPEG. This is an image-specific
reference and user deliverable, NOT an automatic tracing algorithm.
"""
from pathlib import Path
from xml.sax.saxutils import escape

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "samples/fixtures/gemini_pencil_chain"


def make_reference(source: Path) -> str:
    rgb = np.asarray(Image.open(source).convert("RGB"))
    defs, groups = [], []

    def sample(point):
        x, y = point
        c = np.median(rgb[y-1:y+2, x-1:x+2].reshape(-1, 3), axis=0).astype(int)
        return "#{:02x}{:02x}{:02x}".format(*c)

    def gradient(name, start, end, probes, offsets=None):
        if offsets is None:
            offsets = [i/(len(probes)-1) for i in range(len(probes))]
        stops = "".join(
            f'<stop offset="{offset:.5f}" stop-color="{sample(p)}"/>'
            for offset, p in zip(offsets, probes))
        defs.append(f'<linearGradient id="{name}" gradientUnits="userSpaceOnUse" '
                    f'x1="{start[0]}" y1="{start[1]}" x2="{end[0]}" y2="{end[1]}">'
                    f'{stops}</linearGradient>')
        return f"url(#{name})"

    navy = gradient("navy-shading", (550, 470), (490, 584),
                    [(537, 482), (492, 485), (484, 573)])
    # These stops retain the source's glossy inner highlights instead of reducing
    # both link faces to one monotone ramp. Sample only the solid horizontal bands.
    cyan_rows = [475, 478, 482, 486, 490, 494, 495, 560, 563, 566, 569, 572, 576, 580]
    cyan = gradient("cyan-shading", (680, 475.5), (680, 580.5),
                    [(680, y) for y in cyan_rows], [(y-475)/105 for y in cyan_rows])
    cloud = gradient("circuit-shading", (800, 278), (800, 675),
                     [(801, 278), (866, 413), (755, 526), (800, 651)])
    left_cyan = gradient("left-link-shading", (429, 475), (429, 580),
                         [(429, 480), (473, 509), (476, 539), (383, 575)])
    body = gradient("pencil-body-shading", (401, 310), (175, 708),
                    [(434, 378), (330, 529), (240, 672)])
    facet = gradient("pencil-face-shading", (377, 346), (191, 651),
                     [(374, 358), (306, 465), (203, 629)])
    cap = gradient("cap-shading", (385, 246), (478, 319),
                   [(401, 233), (475, 269), (479, 308), (454, 335)])
    cap_face = gradient("cap-face-shading", (396, 245), (459, 335),
                        [(409, 245), (417, 268), (424, 298), (447, 331)])
    collar = gradient("cap-collar-shading", (367, 298), (452, 353),
                      [(367, 306), (391, 322), (420, 341), (447, 352)])
    stripe = gradient("pencil-stripe-shading", (368, 340), (178, 640),
                      [(364, 346), (294, 463), (213, 594), (181, 637)])
    wood = gradient("wood-shading", (159, 655), (215, 708),
                    [(158, 655), (177, 679), (197, 690), (213, 702)])
    wood_light = gradient("wood-highlight-shading", (154, 656), (169, 706),
                          [(155, 656), (157, 677), (156, 699)])
    lead = gradient("graphite-shading", (148, 719), (130, 766),
                    [(150, 719), (147, 738), (132, 762)])
    gold = gradient("gold-shading", (125, 564), (139, 598),
                    [(128, 570), (129, 581), (130, 592)])

    def path(name, d, fill, extra=""):
        return f'<path id="{name}" data-name="{name.replace("-", " ")}" d="{d}" fill="{fill}" {extra}/>'

    def route(name, d, width=16):
        return path(name, d, "none", f'stroke="{cloud}" stroke-width="{width}" '
                    'stroke-linecap="round" stroke-linejoin="round"')

    def group(name, content):
        groups.append(f'<g id="{name}" data-name="{name.replace("-", " ")}" '
                      f'inkscape:label="{name.replace("-", " ")}" '
                      'inkscape:groupmode="layer" i:layer="yes">'+"".join(content)+"</g>")

    group("Cloud-and-circuit", [
        route("cloud-left", "M780 421H725C704 421 687 416 680 403M674 379C675 350 696 328 722 328C740 328 757 338 766 351"),
        route("cloud-arch", "M734 328C744 297 768 277 798 277C831 277 859 301 868 342"),
        route("cloud-right", "M867 343C896 339 920 356 920 382C920 404 903 421 880 421H822", 16),
        route("upper-branch", "M750 493C781 490 801 466 801 435V399"),
        route("center-branch", "M718 526H917"),
        route("upper-fork", "M783 526C824 526 847 504 854 481"),
        route("lower-fork", "M784 526C825 527 854 553 854 582"),
        route("bottom-branch", "M743 576C780 580 801 600 801 633V661"),
    ])
    nodes = []
    for name, x, y, color in [
        ("cloud-left-node", 673, 391, "#00e4ec"),
        ("cloud-top-node", 854, 358, "#00e3ed"),
        ("cloud-center-node", 801, 385, "#00e4ed"),
        ("upper-terminal", 855, 468, "#00e6f2"),
        ("right-terminal", 917, 526, "#f8bc5b"),
        ("lower-terminal", 855, 598, "#ffb75f"),
        ("bottom-terminal", 801, 672, "#0098ed"),
    ]:
        nodes.append(f'<circle id="{name}-rim" cx="{x}" cy="{y}" r="22" fill="{cloud}"/>')
        nodes.append(f'<circle id="{name}-light" cx="{x}" cy="{y}" r="9.5" fill="{color}"/>')
    group("Circuit-terminals", nodes)
    group("Chain", [
        path("middle-link-top", "M466 474C473 472 480 471 487 471H542C566 471 585 485 594 505H565C558 500 553 499 543 499H489C483 489 475 479 466 474Z", navy),
        path("middle-link-bottom", "M429 507C445 510 452 519 452 532C455 547 468 556 483 556H543C552 556 559 553 563 550H594C585 570 567 583 542 583H480C449 583 424 559 424 528C424 521 426 513 429 507Z", navy),
        path("left-link-top", "M407 471H431C462 471 487 496 487 527C487 535 486 542 483 548C468 548 459 538 459 525C459 510 446 499 431 499H391Z", left_cyan),
        path("left-link-bottom", "M354 556C365 558 376 558 385 558H419C427 570 435 578 445 582H385C369 583 353 582 341 578Z", left_cyan),
        path("right-link-top", "M600 506C609 485 627 471 652 471H710C735 471 754 486 764 509H736C730 502 722 499 710 499H652C641 499 633 502 627 506Z", cyan),
        path("right-link-bottom", "M599 550H628C635 555 642 557 652 557H710C722 557 730 551 736 542H765C759 566 737 583 710 583H652C627 583 609 570 599 550Z", cyan),
        path("right-link-upper-highlight", "M613 500C623 486 636 483 652 483H709C725 483 739 490 748 502", "none", 'stroke="#00f5fc" stroke-opacity=".5" stroke-width="5"'),
        path("right-link-lower-highlight", "M613 555C622 567 637 572 652 572H710C727 572 741 564 749 550", "none", 'stroke="#00f4fd" stroke-opacity=".5" stroke-width="5"'),
        '<rect id="chain-crossbar" x="533" y="514" width="128" height="26" rx="13" fill="'+navy+'"/>',
    ])
    group("Pencil", [
        path("pencil-silhouette", "M130 768Q127 770 129 761L140 634L382 242C391 226 402 219 417 223C425 224 431 227 437 231L482 258C501 270 506 291 496 309L253 699Z", body),
        path("pencil-left-facet", "M153 645L359 317L374 326L184 638Q177 648 153 645Z", facet),
        path("pencil-front-facet", "M184 649L376 336L417 361L224 670Q203 678 190 663Q183 657 184 649Z", facet),
        path("pencil-cyan-stripe", "M175 641L367 331L375 336L184 645Z", stripe),
        path("pencil-blue-stripe", "M217 669L412 358L418 362L224 671Z", "#215b86"),
        path("wood-tip", "M153 645Q171 647 182 638Q182 653 190 662Q207 675 224 666Q224 682 234 693L176 730Q161 714 145 711Z", wood),
        path("wood-light-face", "M153 645Q168 647 182 638L166 716L145 711Z", wood_light),
        path("graphite-tip", "M145 711Q165 714 176 730L130 768Z", lead),
        path("graphite-highlight", "M144 724L151 727L140 751Z", "#15cdea"),
        path("cap-shell", "M349 295L382 242C391 226 402 219 417 223C425 224 431 227 437 231L482 258C501 270 506 291 496 309L460 367Z", cap),
        path("cap-face", "M371 288L394 248C401 235 412 234 423 240L472 270C488 278 490 293 480 310L453 352Z", cap_face),
        path("cap-collar", "M358 309L371 288L460 344L447 364Z", collar),
    ])
    stars = []
    for i, (x, y, r) in enumerate([(130, 580, 22), (99, 701, 14), (308, 677, 22), (215, 762, 14)]):
        d = (f"M{x} {y-r}Q{x+r*.18} {y-r*.18} {x+r} {y}"
             f"Q{x+r*.18} {y+r*.18} {x} {y+r}Q{x-r*.18} {y+r*.18} {x-r} {y}"
             f"Q{x-r*.18} {y-r*.18} {x} {y-r}Z")
        stars.append(path(f"sparkle-{i+1}", d, gold))
    for i, (x1, y1, x2, y2) in enumerate([(91, 752, 108, 760), (131, 794, 131, 812), (153, 782, 170, 790)]):
        stars.append(path(f"spark-ray-{i+1}", f"M{x1} {y1}L{x2} {y2}", "none",
                          f'stroke="{wood_light}" stroke-width="8" stroke-linecap="round"'))
    group("Sparkles", stars)
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<svg xmlns="http://www.w3.org/2000/svg" '
            'xmlns:inkscape="http://www.inkscape.org/namespaces/inkscape" '
            'xmlns:i="http://ns.adobe.com/AdobeIllustrator/10.0/" '
            'width="1024" height="1024" viewBox="0 0 1024 1024">\n'
            '<title>Pencil, chain and cloud — clean vector reconstruction</title>\n'
            '<desc>'+escape(__doc__.strip())+'</desc>\n<defs>'+"\n".join(defs)+'</defs>\n'
            '<g id="Background" inkscape:label="Background" inkscape:groupmode="layer" i:layer="yes">'
            '<rect width="1024" height="1024" fill="#fff"/></g>\n'+"\n".join(groups)+'\n</svg>\n')


if __name__ == "__main__":
    destination = FIXTURE / "clean.reference.svg"
    destination.write_text(make_reference(FIXTURE / "source.jpeg"))
    print(destination)
