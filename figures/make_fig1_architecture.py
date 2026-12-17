"""Paper Fig. 1 (ReasonPod architecture), made from one list of boxes and arrows.

Run from the repository root:  python figures/make_fig1_architecture.py
Writes figures/fig1_architecture.png (used in the report) and figures/fig1_architecture.drawio
(the same diagram as an editable file for diagrams.net / draw.io).
To change the figure, edit BOXES, TEXTS and ARROWS below and run the script again,
or open the .drawio file in diagrams.net, edit it there, and use File > Export as > PNG.
"""
from pathlib import Path
from xml.sax.saxutils import escape
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

OUT = Path(__file__).resolve().parent
W, H = 1304, 690                       # canvas in pixels (same size as the original figure)
GROUP = ("#F1F1EE", "#C9C9C2")         # fill, line
BOX = ("#EFEFEB", "#C9C9C2")
CFG = ("#E6F0FB", "#2E7CD6")
NODES = ("#FFFFFF", "#C9C9C2")
TXT, TXT2, LINE = "#1F1F1F", "#555555", "#B9B9B2"

# (id, x, y, w, h, title, [smaller lines], colors, title on top?)
BOXES = [
    ("adv", 22, 16, 424, 460, "Weight advisor (every 15 s)", [], GROUP, True),
    ("watch", 50, 80, 368, 100, "Watch the cluster", ["nodes, pods, metrics-server"], BOX, False),
    ("pick", 50, 214, 368, 100, "Pick the weights", ["K1 fixed, K2 rule, K3 LLM"], BOX, False),
    ("check", 50, 348, 368, 100, "Check, smooth, fall back", ["valid, halfway, max 0.15"], BOX, False),
    ("sch", 857, 16, 424, 460, "TOPSIS scheduler (every 1 s)", [], GROUP, True),
    ("room", 885, 80, 368, 100, "Room check", ["drop full, cordoned, tainted"], BOX, False),
    ("rank", 885, 214, 368, 100, "TOPSIS ranking", ["5 criteria, current weights"], BOX, False),
    ("bind", 885, 348, 368, 100, "Bind and annotate", ["pod keeps the weight version"], BOX, False),
    ("cfg", 502, 182, 298, 156, "ConfigMap", ["reasonpod-weights", "5 weights + version", "source + reason"], CFG, False),
    ("nodes", 22, 533, 1259, 92, "Kubernetes nodes on AWS EKS", ["3 x m5.xlarge, or 6 mixed nodes (c5, m5, r5.xlarge)"], NODES, False),
]
# free text: (x, y, text, size, color)
TEXTS = [
    (651, 378, "advisor writes on change", 13, TXT2),
    (651, 406, "scheduler reads each cycle", 13, TXT2),
    (249, 505, "cluster state", 13, TXT2),
    (1055, 505, "pod bound to best node", 13, TXT2),
    (652, 662, "K0 uses the default kube-scheduler on the same jobs; K1 to K3 use this path.", 13, TXT2),
]
# arrows as point lists (last point gets the arrow head)
ARROWS = [
    [(234, 180), (234, 214)], [(234, 314), (234, 348)],
    [(1069, 180), (1069, 214)], [(1069, 314), (1069, 348)],
    [(418, 398), (460, 398), (460, 296), (502, 296)],
    [(800, 262), (885, 262)],
    [(234, 533), (234, 476)],
    [(1069, 476), (1069, 533)],
]
LABEL_RIGHT = {"cluster state": "left", "pod bound to best node": "right"}


def draw_png(path):
    fig = plt.figure(figsize=(W / 100, H / 100), dpi=200)
    ax = fig.add_axes([0, 0, 1, 1]); ax.set_xlim(0, W); ax.set_ylim(H, 0); ax.axis("off")
    for bid, x, y, w, h, title, lines, (fc, ec), top in BOXES:
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=14",
                                    fc=fc, ec=ec, lw=2.4 if bid == "cfg" else 1.4))
        if top:
            ax.text(x + w / 2, y + 32, title, ha="center", va="center", fontsize=14, weight="bold", color=TXT)
        else:
            n = len(lines); step = 25
            y0 = y + h / 2 - (n * step) / 2
            ax.text(x + w / 2, y0 + 2, title, ha="center", va="center", fontsize=14, weight="bold", color=TXT)
            for i, l in enumerate(lines):
                ax.text(x + w / 2, y0 + 2 + step * (i + 1), l, ha="center", va="center", fontsize=12.5, color=TXT2)
    for x, y, t, s, c in TEXTS:
        ha = "center"
        if t == "cluster state": ha = "left"
        if t == "pod bound to best node": ha = "right"
        ax.text(x, y, t, ha=ha, va="center", fontsize=s * 0.96, color=c)
    for pts in ARROWS:
        xs, ys = zip(*pts)
        ax.plot(xs[:-1] + (xs[-1],), ys[:-1] + (ys[-1],), color=LINE, lw=1.6, solid_capstyle="butt")
        ax.annotate("", xy=pts[-1], xytext=pts[-2],
                    arrowprops=dict(arrowstyle="-|>", color=LINE, lw=1.6, mutation_scale=16, shrinkA=0, shrinkB=0))
    fig.savefig(path, dpi=200, facecolor="white")
    plt.close(fig)


def write_drawio(path):
    cells = ['<mxCell id="0"/>', '<mxCell id="1" parent="0"/>']
    for bid, x, y, w, h, title, lines, (fc, ec), top in BOXES:
        val = f"<b>{escape(title)}</b>" + "".join(f"<br><font color='{TXT2}'>{escape(l)}</font>" for l in lines)
        va = "top" if top else "middle"
        style = (f"rounded=1;arcSize=6;whiteSpace=wrap;html=1;fillColor={fc};strokeColor={ec};"
                 f"strokeWidth={2 if bid == 'cfg' else 1};fontSize=14;verticalAlign={va};spacingTop={10 if top else 0};")
        cells.append(f'<mxCell id="{bid}" value="{escape(val, {chr(34): "&quot;"})}" style="{style}" vertex="1" parent="1">'
                     f'<mxGeometry x="{x}" y="{y}" width="{w}" height="{h}" as="geometry"/></mxCell>')
    for i, (x, y, t, s, c) in enumerate(TEXTS):
        tw = 9 * len(t)
        align = "center"; x0 = x - tw / 2
        if t == "cluster state": align, x0 = "left", x
        if t == "pod bound to best node": align, x0 = "right", x - tw
        cells.append(f'<mxCell id="t{i}" value="{escape(t)}" style="text;html=1;align={align};verticalAlign=middle;'
                     f'fontSize={s};fontColor={c};" vertex="1" parent="1">'
                     f'<mxGeometry x="{x0}" y="{y - 12}" width="{tw}" height="24" as="geometry"/></mxCell>')
    for i, pts in enumerate(ARROWS):
        (sx, sy), (tx, ty) = pts[0], pts[-1]
        mids = "".join(f'<mxPoint x="{px}" y="{py}"/>' for px, py in pts[1:-1])
        cells.append(f'<mxCell id="a{i}" style="endArrow=block;endFill=1;html=1;strokeColor={LINE};strokeWidth=2;rounded=0;" '
                     f'edge="1" parent="1"><mxGeometry relative="1" as="geometry">'
                     f'<mxPoint x="{sx}" y="{sy}" as="sourcePoint"/><mxPoint x="{tx}" y="{ty}" as="targetPoint"/>'
                     + (f'<Array as="points">{mids}</Array>' if mids else "") + '</mxGeometry></mxCell>')
    xml = ('<mxfile host="ReasonPod make_fig1_architecture.py"><diagram name="Fig. 1 ReasonPod architecture">'
           f'<mxGraphModel dx="{W}" dy="{H}" grid="1" gridSize="10" page="1" pageWidth="{W}" pageHeight="{H}">'
           '<root>' + "".join(cells) + '</root></mxGraphModel></diagram></mxfile>\n')
    Path(path).write_text(xml, encoding="utf-8")


if __name__ == "__main__":
    draw_png(OUT / "fig1_architecture.png")
    write_drawio(OUT / "fig1_architecture.drawio")
    print("wrote", OUT / "fig1_architecture.png", "and", OUT / "fig1_architecture.drawio")
