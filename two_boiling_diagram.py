# Process flow diagram for TwoBoiling objects.
#
# Main streams show flow, Brix and purity; internal splits retain tags.
# Massecuite properties appear inside pans. Full tables are optional.
#
# Topology (matches TwoBoiling._solve):
#   syrup+remelt -> A / Grain / C       A mol -> A top-off / Grain / C
#   Grain massecuite -> C pans          C: pan -> cryst -> reheater -> cen
#   C magma -> A footing + remelt       A sugar -> Raw Sugar
#   C molasses -> Final Molasses        remelt -> back to syrup

import matplotlib.pyplot as plt
import matplotlib.patches as mpatches


def _collect_streams(tb):
    """Return [(tag, name, flow_lb_hr, brix, purity)] for the stream table."""
    saf = tb.syrup_as_fed

    def split(stream, pct):
        return stream.flow_lb_per_hr * pct / 100

    am   = tb._a_mol_diluted
    cmag = tb._c_magma
    a_s  = tb.A_centrifugals.sugar_stream
    cr   = tb._c_remelt

    def pan_masse(pan):
        return pan.massecuite_flow_lb_hr, pan.masse_brix, pan.masse_purity

    rows = [
        (1,  "Syrup",  tb.syrup.flow_lb_per_hr, tb.syrup.brix, tb.syrup.purity),
        (2,  "Remelt",  cr.flow_lb_per_hr, cr.brix, cr.purity),
        (3,  "Syrup to A Pans",         split(saf, tb.syrup_to_A_pans_pct), saf.brix, saf.purity),
        (4,  "Syrup to Grain Pans",     split(saf, tb.syrup_to_grain_pct),  saf.brix, saf.purity),
        (5,  "Syrup to C Pans",         split(saf, tb.syrup_to_C_pct),      saf.brix, saf.purity),
        (6,  "A Massecuite",            *pan_masse(tb.A_pans)),
        (7,  "A Sugar (Raw Sugar)",     a_s.flow_lb_per_hr, a_s.brix, a_s.purity),
        (8,  "A Molasses (diluted)",    am.flow_lb_per_hr, am.brix, am.purity),
        (9,  "A Mol Top-off to A Pans", split(am, tb.a_mol_top_off_pct), am.brix, am.purity),
        (10, "A Molasses to Grain",     split(am, tb.a_mol_to_grain_pct), am.brix, am.purity),
        (11, "A Molasses to C Pans",    split(am, tb.a_mol_to_C_pans_pct), am.brix, am.purity),
        (12, "Grain Massecuite",        *pan_masse(tb.grain_pans)),
        (13, "C Massecuite",            *pan_masse(tb.C_pans)),
        (14, "C Sugar",                 tb.C_centrifugals.sugar_stream.flow_lb_per_hr,
                                        tb.C_centrifugals.sugar_stream.brix,
                                        tb.C_centrifugals.sugar_stream.purity),
        (15, "C Magma",                 cmag.flow_lb_per_hr, cmag.brix, cmag.purity),
        (16, "C Magma to A Footing",    split(cmag, 100 - tb.c_magma_remelt_pct), cmag.brix, cmag.purity),
        (17, "C Magma to Remelt",       split(cmag, tb.c_magma_remelt_pct),       cmag.brix, cmag.purity),
        (18, "C Final Molasses",        tb._final_molasses_out.flow_lb_per_hr,
                                        tb._final_molasses_out.brix,
                                        tb._final_molasses_out.purity),
        (19, "C Molasses Top-off to C Pans", tb._c_mol_top_off.flow_lb_per_hr,
                                             tb._c_mol_top_off.brix, tb._c_mol_top_off.purity),
    ]
    return rows


def _collect_water(tb):
    """Water streams not drawn: (left_rows, right_rows, totals)."""
    c_mingler = tb._c_magma.flow_lb_per_hr - tb.C_centrifugals.sugar_stream.flow_lb_per_hr
    c_remelt  = tb._c_remelt.flow_lb_per_hr - tb._c_magma_to_rmlt.flow_lb_per_hr
    a_dil     = tb._a_mol_diluted.flow_lb_per_hr - tb.A_centrifugals.molasses_stream.flow_lb_per_hr

    left = [
        ("A Centrifugal Wash Water", tb.A_centrifugals.wash_water_lb_hr),
        ("C Centrifugal Wash Water", tb.C_centrifugals.wash_water_lb_hr),
        ("C Magma Mingler Water",    c_mingler),
        ("C Remelt Water",           c_remelt),
    ]
    c_top_off_dil = tb._c_mol_top_off.flow_lb_per_hr - tb._c_mol_top_off_non_dilute.flow_lb_per_hr

    right = [
        ("A Molasses Dilution Water",   a_dil),
        ("C Molasses Top-off Dilution Water", c_top_off_dil),
        ("A Pans Water Evaporated",     tb.A_pans.water_evaporated_lb_hr),
        ("Grain Pans Water Evaporated", tb.grain_pans.water_evaporated_lb_hr),
        ("C Pans Water Evaporated",     tb.C_pans.water_evaporated_lb_hr),
    ]
    total_in   = tb.total_water.flow_lb_per_hr
    total_evap = (tb.A_pans.water_evaporated_lb_hr + tb.grain_pans.water_evaporated_lb_hr
                  + tb.C_pans.water_evaporated_lb_hr)
    return left, right, (total_in, total_evap)


def plot_two_boiling(tb, show: bool = True, save_path: str = None,
                     include_table: bool = False, *,
                      display_dpi: float = 100, export_dpi: float = 300) -> plt.Figure:
    """Draw an annotated PFD with a compact utility summary.

    Set include_table=True for all stream, water and pan heating-steam tables.
    display_dpi controls the interactive canvas; export_dpi controls raster
    exports. A .pdf or .svg save_path preserves vector lines and text.
    """
    DW, DH = 25.0, 15.8
    stream_rows = {r[0]: r for r in _collect_streams(tb)}

    SYRC = '#1e8449'   # syrup / feed
    MASC = '#6c3483'   # massecuite
    SUGC = '#d35400'   # sugar / raw sugar
    MOLC = '#a04000'   # molasses
    MAGC = '#b7950b'   # magma / footings
    RMC  = '#2980b9'   # remelt
    FINC = '#7b241c'   # final molasses
    EQ_EC, EQ_FC = '#2471a3', '#d6eaf8'
    GRAY = '#5d6d7e'

    if include_table:
        fig = plt.figure(figsize=(24.0, 35.0), dpi=display_dpi)
        gs  = fig.add_gridspec(3, 1, height_ratios=[13.7, 8.8, 2.8], hspace=0.03)
        ax  = fig.add_subplot(gs[0])
        axt = fig.add_subplot(gs[1])
        axt.axis('off')
        axs = fig.add_subplot(gs[2])
        axs.axis('off')
    else:
        fig, ax = plt.subplots(figsize=(24.0, 13.5), dpi=display_dpi)
        axt = None
        fig.subplots_adjust(left=0.015, right=0.99, bottom=0.02, top=0.99)
    fig.patch.set_facecolor('#f8f9fa')

    ax.set_xlim(-2.0, DW + 3.5)
    ax.set_ylim(-1.8, DH + 0.15)
    ax.set_aspect('equal')
    ax.axis('off')

    # ── Drawing helpers ───────────────────────────────────────────────────
    def arr(x1, y1, x2, y2, color, lw=1.7):
        ann = ax.annotate('', xy=(x2, y2), xytext=(x1, y1),
                          arrowprops=dict(arrowstyle='->', color=color, lw=lw,
                                          shrinkA=0, shrinkB=0), clip_on=False)
        ann.arrow_patch.set_zorder(4)

    def seg(pts, color, lw=1.7):
        xs, ys = zip(*pts)
        ax.plot(xs, ys, color=color, lw=lw, zorder=3, clip_on=False,
                solid_joinstyle='miter')

    def dot(x, y, color):
        ax.add_patch(mpatches.Circle((x, y), 0.09, color=color, zorder=5))

    def tag(x, y, num, color):
        ax.add_patch(mpatches.Circle((x, y), 0.30, facecolor='white',
                                     edgecolor=color, lw=1.6, zorder=6))
        ax.text(x, y, str(num), ha='center', va='center', fontsize=10.5,
                fontweight='bold', color=color, zorder=7)

    def lbl(x, y, text, fs=9, color='#1c2833', bold=False, ha='center', va='center'):
        ax.text(x, y, text, ha=ha, va=va, fontsize=fs, color=color,
                fontweight='bold' if bold else 'normal', zorder=7, clip_on=False)

    def pan(cx, y0, name, w=2.4):
        h = w / 2
        pts = [(cx - h, y0), (cx - h, y0 + 1.7), (cx - 0.5, y0 + 2.05),
               (cx - 0.5, y0 + 2.55), (cx + 0.5, y0 + 2.55), (cx + 0.5, y0 + 2.05),
               (cx + h, y0 + 1.7), (cx + h, y0)]
        ax.add_patch(mpatches.Polygon(pts, closed=True, facecolor=EQ_FC,
                                      edgecolor=EQ_EC, lw=2.0, zorder=2))
        number = {'A': 6, 'Grain': 12, 'C': 13}[name]
        row = stream_rows[number]
        lbl(cx, y0 + 1.55, name, fs=12, bold=True, color='#1a3a5c')
        lbl(cx, y0 + 0.70,
            f'Massecuite [{number}]\n{row[2]:,.0f} lb/hr\n'
            f'Brix: {row[3]:.2f}%\nPurity: {row[4]:.1f}%', fs=12, color='#1a3a5c')

    def cen(cx, y0, name):
        pts = [(cx - 0.85, y0 + 1.0), (cx + 0.85, y0 + 1.0),
               (cx + 0.45, y0), (cx - 0.45, y0)]
        ax.add_patch(mpatches.Polygon(pts, closed=True, facecolor=EQ_FC,
                                      edgecolor=EQ_EC, lw=1.8, zorder=2))
        lbl(cx, y0 + 0.5, name, fs=10.5, color=GRAY)

    def mingler(cx, cy, name):
        ax.add_patch(mpatches.Rectangle((cx - 0.8, cy - 0.25), 1.6, 0.5,
                                        facecolor='white', edgecolor=EQ_EC,
                                        lw=1.6, zorder=2))
        lbl(cx, cy, name, fs=10.5, color=GRAY)

    def tank(cx, cy, w, h, name):
        ax.plot([cx - w/2, cx - w/2, cx + w/2, cx + w/2],
                [cy + h/2, cy - h/2, cy - h/2, cy + h/2],
                color=EQ_EC, lw=1.8, zorder=2)
        lbl(cx, cy, name, fs=10.5, color=GRAY)

    def heatx_box(cx, cy, name):
        s = 0.42
        ax.add_patch(mpatches.Rectangle((cx - s, cy - s), 2*s, 2*s,
                                        facecolor='white', edgecolor=EQ_EC, lw=1.6, zorder=2))
        ax.plot([cx - s, cx + s], [cy - s, cy + s], color=EQ_EC, lw=1.0, zorder=3)
        ax.plot([cx - s, cx + s], [cy + s, cy - s], color=EQ_EC, lw=1.0, zorder=3)
        lbl(cx + 0.65, cy, name, fs=10.5, color=GRAY, ha='left')

    def reheater(cx, cy, name):
        ax.add_patch(mpatches.Circle((cx, cy), 0.45, facecolor='white',
                                     edgecolor=EQ_EC, lw=1.6, zorder=2))
        lbl(cx, cy, '~', fs=13, color=EQ_EC, bold=True)
        lbl(cx + 0.65, cy, name, fs=10.5, color=GRAY, ha='left')

    # ── Equipment placement ───────────────────────────────────────────────
    PX = {'A': 4.0, 'GR': 11.0, 'C': 18.0}
    Y0   = 10.0
    NECK = Y0 + 2.55
    Y_SYR, Y_ATOP = 13.6, 14.9
    CEN0 = 7.0

    pan(PX['A'],  Y0, 'A')
    pan(PX['GR'], Y0, 'Grain')
    pan(PX['C'],  Y0, 'C')

    cen(PX['A'], CEN0, 'A Cen')
    heatx_box(PX['C'], 8.0, 'Cooling\nCryst')
    reheater(PX['C'], 6.5, 'Reheater')
    cen(PX['C'], 4.4, 'C Cen')

    mingler(PX['C'], 3.30, 'C Mingler')
    tank(11.0, 1.65, 1.8, 0.9, 'Remelt')

    # ══ Streams ═══════════════════════════════════════════════════════════
    # 1 syrup from evaporators, 2 remelt return joining it
    seg([(0.5, Y_SYR), (PX['C'] - 0.25, Y_SYR)], SYRC, lw=2.2)
    tag(0.8, Y_SYR, 1, SYRC)
    dot(1.3, Y_SYR, SYRC)
    seg([(10.1, 1.65), (1.3, 1.65), (1.3, Y_SYR - 0.5)], RMC) # now out the left of tank
    arr(1.3, Y_SYR - 0.5, 1.3, Y_SYR, RMC)
    tag(1.3, 7.8, 2, RMC)

    # 3/4/5 syrup drops into A, Grain, and C necks
    for x, t in [(PX['A'] - 0.25, 3), (PX['GR'] - 0.25, 4), (PX['C'] - 0.25, 5)]:
        dot(x, Y_SYR, SYRC)
        arr(x, Y_SYR, x, NECK, SYRC)
        tag(x, 13.05, t, SYRC)

    # 16 C magma footing, looped over the top, into A neck
    seg([(PX['C'], 2.6), (24.0, 2.6), (24.0, Y_ATOP), (PX['A'] + 0.25, Y_ATOP)], MAGC)
    arr(PX['A'] + 0.25, Y_ATOP, PX['A'] + 0.25, NECK, MAGC)
    tag(10.5, Y_ATOP, 16, MAGC)

    # 6/13 massecuites: pan -> centrifugal (or crystallizer for C)
    arr(PX['A'], Y0, PX['A'], CEN0 + 1.0, MASC, lw=2.0)
    tag(PX['A'], 9.0, 6, MASC)
    arr(PX['C'], Y0, PX['C'], 8.42, MASC, lw=2.0)
    tag(PX['C'], 9.2, 13, MASC)

    # C chain: cryst -> reheater -> C cen
    arr(PX['C'], 7.58, PX['C'], 6.95, MASC)
    arr(PX['C'], 6.05, PX['C'], 5.4, MASC)

    # 7 A sugar -> raw sugar
    arr(PX['A'], CEN0, PX['A'], (CEN0 - 4), SUGC, lw=2.2)
    tag(PX['A'], (CEN0 - 2), 7, SUGC)

    # 8..11 A molasses (diluted) splits: top-off to A, Grain, C
    y1 = 6.2
    seg([(PX['A'] + 0.8, CEN0 + 0.45), (PX['A'] + 1.5, CEN0 + 0.45),
         (PX['A'] + 1.5, y1), (16.4, y1)], MOLC)
    tag(6.5, y1, 8, MOLC)
    dot(PX['A'] + 1.5, y1, MOLC)                        # top-off back to A
    seg([(PX['A'] + 1.5, y1), (PX['A'] + 1.5, 11.5)], MOLC)
    arr(PX['A'] + 1.5, 11.5, PX['A'] + 1.2, 11.5, MOLC)
    tag(PX['A'] + 1.5, 9.4, 9, MOLC)
    dot(9.3, y1, MOLC)                                  # -> Grain
    seg([(9.3, y1), (9.3, 10.8)], MOLC)
    arr(9.3, 10.8, PX['GR'] - 1.2, 10.8, MOLC)
    tag(9.3, 9.0, 10, MOLC)
    seg([(16.4, y1), (16.4, 10.8)], MOLC)               # -> C
    arr(16.4, 10.8, PX['C'] - 1.2, 10.8, MOLC)
    tag(16.4, 8.8, 11, MOLC)

    # 12 grain massecuite -> C pan
    seg([(PX['GR'], Y0), (PX['GR'], 9.0), (15.0, 9.0), (15.0, 11.3)], MASC)
    arr(15.0, 11.3, PX['C'] - 1.2, 11.3, MASC)
    tag(13.0, 9.0, 12, MASC)

    # 14/15/17 C sugar -> mingler -> magma -> junction (A footing + remelt)
    arr(PX['C'], 4.4, PX['C'], 3.55, SUGC)
    tag(PX['C'], 3.95, 14, SUGC)
    seg([(PX['C'], 3.05), (PX['C'], 2.6)], MAGC)
    tag(PX['C'] - 0.55, 2.82, 15, MAGC)
    dot(PX['C'], 2.6, MAGC)
    seg([(PX['C'], 2.6), (PX['C'], 0.6), (12.5, 0.6), (12.5, 1.65)], MAGC)
    arr(12.5, 1.65, 11.9, 1.65, MAGC)
    tag(15.5, 0.6, 17, MAGC)

    # 18 final molasses out
    arr(PX['C'] + 0.85, 4.85, 25.8, 4.85, FINC, lw=2.2)
    tag(21.0, 4.85, 18, FINC)

    # 19 C molasses top-off — taps the same point the final molasses leaves
    # from, but heads up and over (clear of the C-magma footing loop at
    # x=24.0) before dropping into C pan's right side.
    dot(PX['C'] + 0.85, 4.85, MOLC)
    seg([(PX['C'] + 0.85, 4.85), (20.3, 4.85), (20.3, 11.0)], MOLC)
    arr(20.3, 11.0, PX['C'] + 1.2, 11.0, MOLC)
    tag(20.3, 7.0, 19, MOLC)

    # Main-stream properties; split paths retain their numbered tags.
    full_labels = {
        1: (1, 14.55, SYRC, 'right'),
        2: (0.8, 7.8, RMC, 'right'),
        8: (7, 5.15, MOLC, 'center'),
        15: (24.6, 2.5, '#806600', 'left'),
        18: (24.6, 4, FINC, 'left'),
        7: (4, 2.25, SUGC, 'center'),
    }
    for number, (x, y, color, align) in full_labels.items():
        _, name, flow, brix, purity = stream_rows[number]
        lbl(x, y, f'{name} [{number}]\n{flow:,.0f} lb/hr\n'
            f'Brix: {brix:.2f}%\nPurity: {purity:.1f}%',
            fs=12, color=color, ha=align)

    lbl(DW / 2, DH - 0.15, 'Two Boiling — Pan Floor PFD', fs=15, bold=True)

    pans = [('A', tb.A_pans), ('Grain', tb.grain_pans), ('C', tb.C_pans)]
    steam_types = {0: 'Exhaust', 1: 'V1', 2: 'V2', 3: 'V3', 4: 'V4'}
    wleft, wright, (total_in, total_evap) = _collect_water(tb)
    steam_by_source = {}
    for _, pan_unit in pans:
        source = steam_types.get(pan_unit.steam_type, str(pan_unit.steam_type))
        steam_by_source[source] = steam_by_source.get(source, 0.0) + pan_unit.steam_flow_lb_hr
    steam_summary = '; '.join(f'{source}: {flow:,.0f}' for source, flow in steam_by_source.items())
    lbl(DW / 2, -1.15,
        f'Fresh water: {total_in:,.0f} lb/hr  |  Evaporated: {total_evap:,.0f} lb/hr\n'
        f'Pan heating steam (lb/hr) — {steam_summary}', fs=10, color=GRAY)

    # ══ Stream table ══════════════════════════════════════════════════════
    if not include_table:
        if save_path:
            fig.savefig(save_path, dpi=export_dpi, bbox_inches='tight')
        if show:
            plt.show()
        return fig

    def style(tab, name_col):
        tab.auto_set_font_size(False)
        tab.set_fontsize(12)
        for (r, c), cell in tab.get_celld().items():
            cell.set_edgecolor('#bfbfbf')
            if r == 0:
                cell.set_facecolor('#305496')
                cell.set_text_props(color='white', fontweight='bold', ha='center')
            elif r % 2 == 0:
                cell.set_facecolor('#f2f2f2')
            if c == name_col and r > 0:
                cell.set_text_props(ha='left')

    rows = _collect_streams(tb)
    half = (len(rows) + 1) // 2
    col_labels = ['#', 'Stream', 'Flow (lb/hr)', 'Brix', 'Purity']

    def fmt(r):
        return [str(r[0]), r[1], f'{r[2]:,.0f}', f'{r[3]:.1f}', f'{r[4]:.1f}']

    for block, bbox in [(rows[:half], [0.01, 0.42, 0.47, 0.56]),
                        (rows[half:], [0.52, 0.42, 0.47, 0.56])]:
        tab = axt.table(cellText=[fmt(r) for r in block], colLabels=col_labels,
                        cellLoc='right', bbox=bbox)
        style(tab, name_col=1)
        tab.auto_set_column_width([0, 1, 2, 3, 4])

    axt.text(0.5, 0.385, 'STREAMS NOT SHOWN — WATER', transform=axt.transAxes,
             fontsize=10.5, fontweight='bold', color='#305496', ha='center')

    wcols = ['Stream', 'Flow (lb/hr)']
    for block, bbox in [(wleft,  [0.01, 0.06, 0.47, 0.30]),
                        (wright, [0.52, 0.06, 0.47, 0.30])]:
        tab = axt.table(cellText=[[n, f'{f:,.0f}'] for n, f in block],
                        colLabels=wcols, cellLoc='right', bbox=bbox)
        style(tab, name_col=0)
        tab.auto_set_column_width([0, 1])

    axt.text(0.01, 0.008,
             f'Total fresh water in (wash + mingler + remelt + dilution) = {total_in:,.0f} lb/hr'
             f'        Total water evaporated (all pans) = {total_evap:,.0f} lb/hr',
             transform=axt.transAxes, fontsize=9, color='#1c2833', fontweight='bold')

    steam_cells = [[name, steam_types.get(pan.steam_type, str(pan.steam_type)),
                    f'{pan.steam_flow_lb_hr:,.0f}'] for name, pan in pans]
    steam_cells.append(['TOTAL', '', f'{sum(pan.steam_flow_lb_hr for _, pan in pans):,.0f}'])
    axs.text(0.5, 0.96, 'PAN HEATING STEAM', transform=axs.transAxes,
             fontsize=12, fontweight='bold', color='#305496', ha='center')
    tab = axs.table(cellText=steam_cells, colLabels=['Pan', 'Steam Type', 'Flow (lb/hr)'],
                    cellLoc='right', bbox=[0.25, 0.04, 0.50, 0.82])
    style(tab, name_col=0)
    tab.auto_set_column_width([0, 1, 2])

    if save_path:
        fig.savefig(save_path, dpi=export_dpi, bbox_inches='tight')
    if show:
        plt.show()
    return fig

