# Process flow diagram for JuiceHeatingStation objects.
#
# Two layouts, matching the notebook sketch:
#   parallel — juice header along the bottom feeds each heater; hot juice
#              collects in a top header and leaves right ("to flash tank").
#   series   — juice passes through the heaters left-to-right.
# Every heater gets heating steam in the top and condensate out the bottom.
# Plain stream labels show juice and steam properties beside the numbered tags.
# Detailed stream and heater performance tables remain available in the Excel export.

import matplotlib.pyplot as plt
import matplotlib.patches as mpatches


def _collect_streams(st):
    """[(tag, name, lb/hr, temp_F, psia)] in tag order for either mode."""
    rows = []
    k = 1
    if st.mode == 'parallel':
        rows.append((k, "Juice In", st.cold_stream.flow_lb_per_hr,
                     st.cold_stream.temp_deg_F, "")); k += 1
        for h in st.heaters:
            rows.append((k, f"Juice to {h.name}", h.cold_stream.flow_lb_per_hr,
                         h.cold_stream.temp_deg_F, "")); k += 1
        for h in st.heaters:
            rows.append((k, f"Hot Juice from {h.name}", h.juice_out.flow_lb_per_hr,
                         h.juice_out.temp_deg_F, "")); k += 1
        rows.append((k, "Hot Juice (combined)", st.juice_out.flow_lb_per_hr,
                     st.juice_out.temp_deg_F, "")); k += 1
    else:  # series
        rows.append((k, "Juice In", st.cold_stream.flow_lb_per_hr,
                     st.cold_stream.temp_deg_F, "")); k += 1
        for h in st.heaters[:-1]:
            rows.append((k, f"Juice out of {h.name}", h.juice_out.flow_lb_per_hr,
                         h.juice_out.temp_deg_F, "")); k += 1
        rows.append((k, "Hot Juice Out", st.juice_out.flow_lb_per_hr,
                     st.juice_out.temp_deg_F, "")); k += 1
    for h in st.heaters:
        rows.append((k, f"Steam to {h.name}", h.steam_required_lb_per_hr,
                     h.hot_stream.T, h.hot_stream.P)); k += 1
    for h in st.heaters:
        rows.append((k, f"Condensate from {h.name}", h.steam_required_lb_per_hr,
                     h.hot_stream.T, h.hot_stream.P)); k += 1
    return rows


def plot_juice_heating_station(st, show: bool = True, save_path: str = None,
                               include_table: bool = False) -> plt.Figure:
    """Draw only the station PFD. include_table is retained for call compatibility."""
    n = len(st.heaters)
    PITCH, HW, HH = 11.0, 2.8, 1.7
    CY = 6.0
    centers = [6.5 + i * PITCH for i in range(n)]
    DW, DH = centers[-1] + 7.0, 14.0
    JC, STMC, CNDC = '#1e8449', '#c0392b', '#526166'
    EQ_EC, EQ_FC = '#2471a3', '#d6eaf8'
    steam_types = {0: 'Exhaust', 1: 'V1', 2: 'V2', 3: 'V3', 4: 'V4'}

    fig, ax = plt.subplots(figsize=(max(13.0, DW * 0.62), (DH + 2.5) * 0.62), dpi=300)
    fig.patch.set_facecolor('#f8f9fa')
    ax.set_xlim(0, DW)
    ax.set_ylim(-2.5, DH)
    ax.set_aspect('equal')
    ax.axis('off')

    def arr(x1, y1, x2, y2, color, lw=1.8):
        ax.annotate('', xy=(x2, y2), xytext=(x1, y1),
                    arrowprops=dict(arrowstyle='->', color=color, lw=lw,
                                    shrinkA=0, shrinkB=0), zorder=4)

    def seg(pts, color, lw=1.8):
        xs, ys = zip(*pts)
        ax.plot(xs, ys, color=color, lw=lw, zorder=3)

    def dot(x, y, color):
        ax.add_patch(mpatches.Circle((x, y), 0.09, color=color, zorder=5))

    def tag(x, y, num, color):
        ax.add_patch(mpatches.Circle((x, y), 0.30, facecolor='white',
                                     edgecolor=color, lw=1.6, zorder=6))
        ax.text(x, y, str(num), ha='center', va='center', fontsize=10.5,
                fontweight='bold', color=color, zorder=7)

    def lbl(x, y, text, fs=12, color='#1c2833', bold=False, ha='center', va='center'):
        ax.text(x, y, text, ha=ha, va=va, fontsize=fs, color=color,
                fontweight='bold' if bold else 'normal', zorder=7, clip_on=False)

    def juice_label(x, y, name, stream, number, ha='center', va='center', detailed=True):
        text = (f'{name} [{number}]\n'
                f'Flow: {stream.flow_lb_per_hr:,.0f} lb/hr\n'
                f'Temp: {stream.temp_deg_F:.1f}\u00b0F')
        if detailed:
            text += (f'\nBrix: {stream.brix:.2f}%\n'
                     f'Cp: {stream.cp_btu_per_lb_deg_F:.4f} BTU/(lb\u00b7\u00b0F)')
        lbl(x, y, text, color=JC, ha=ha, va=va)

    steam_tag0 = (2 * n + 3) if st.mode == 'parallel' else (n + 2)
    for i, (cx, h) in enumerate(zip(centers, st.heaters)):
        ax.add_patch(mpatches.Rectangle((cx - HW, CY - HH), 2 * HW, 2 * HH,
                                        facecolor=EQ_FC, edgecolor=EQ_EC,
                                        lw=1.8, zorder=2))
        # Keep the name and performance data inside an enlarged heater symbol.
        lbl(cx, CY + HH - 0.35, h.name, fs=10.5, bold=True, color='#1a3a5c')
        lbl(cx, CY + HH - 0.80,
            f'Surface (installed): {h.installed_area_ft2:,.0f} ft\u00b2\n'
            f'Surface (required): {h.required_area_ft2:,.0f} ft\u00b2\n'
            f'Q: {h.Q_btu_per_hr:,.0f} BTU/hr\n'
            f'U: {h.U:,.0f} BTU/(hr\u00b7ft\u00b2\u00b7\u00b0F)\n'
            f'LMTD: {h.LMTD_degF:.1f}\u00b0F',
            color='#1a3a5c', va='top')

        y_steam_arr = 10.0
        y_steam_tag = 9
        arr(cx - 0.8, y_steam_arr, cx - 0.8, CY + HH, STMC)
        tag(cx - 0.8, y_steam_tag, steam_tag0 + i, STMC)
        source = steam_types.get(h.steam_type, str(h.steam_type))
        lbl(cx - 1.35, y_steam_tag,
            f'Heating Steam [{steam_tag0 + i}]\nType: {source}\n'
            f'Flow: {h.steam_required_lb_per_hr:,.0f} lb/hr\n'
            f'Temp: {h.hot_stream.T:.1f}\u00b0F\n'
            f'Pressure: {h.hot_stream.P:.2f} psia\n'
            f'Latent heat: {h.hot_stream.h_fg:,.1f} BTU/lb',
            color=STMC, ha='right')

        y_cond = 3.0
        seg([(cx + 1.2, CY - HH), (cx + 1.2, y_cond)], CNDC)
        arr(cx + 1.2, y_cond, cx + 2.8, y_cond, CNDC)
        tag(cx + 2.0, y_cond, steam_tag0 + n + i, CNDC)
        lbl(cx + 1.4, y_cond + 1.1,
            f'Condensate [{steam_tag0 + n + i}]\n'
            f'Flow: {h.steam_required_lb_per_hr:,.0f} lb/hr',
            color=CNDC, ha='left', va='top')

    if st.mode == 'parallel':
        y_juice_in_1 = 1.8
        seg([(0.8, y_juice_in_1), (centers[-1] - 1.0, y_juice_in_1)], JC, lw=2.2)
        tag(1.6, y_juice_in_1, 1, JC)
        juice_label(0.8, y_juice_in_1 - 0.5, 'Juice In', st.cold_stream, 1, ha='left', va='top')
        for i, (cx, h) in enumerate(zip(centers, st.heaters)):
            if i < n - 1:
                dot(cx - 1.0, y_juice_in_1, JC)
            arr(cx - 1.0, y_juice_in_1, cx - 1.0, CY - HH, JC)
            tag(cx - 1.0, 3.1, 2 + i, JC)
            juice_label(cx - 1.55, 3.1, 'Juice In', h.cold_stream, 2 + i, ha='right', detailed=False)

        y_juice_out_1 = 12.5
        seg([(centers[0] + 1.0, y_juice_out_1), (DW - 1.2, y_juice_out_1)], JC, lw=2.2)
        arr(DW - 1.2, y_juice_out_1, DW - 0.5, y_juice_out_1, JC, lw=2.2)
        for i, (cx, h) in enumerate(zip(centers, st.heaters)):
            seg([(cx + 1.0, CY + HH), (cx + 1.0, y_juice_out_1)], JC)
            if i > 0:
                dot(cx + 1.0, y_juice_out_1, JC)
            tag(cx + 1.0, 8.7, n + 2 + i, JC)
            juice_label(cx + 1.55, 8.7, 'Hot Juice', h.juice_out, n + 2 + i, ha='left', detailed=False)
        tag(centers[-1] + 4.0, y_juice_out_1, 2 * n + 2, JC)
        juice_label(DW - 0.5, 12.1, 'Hot Juice (combined)', st.juice_out,
                    2 * n + 2, ha='right', va='top')
    else:
        arr(0.8, CY, centers[0] - HW, CY, JC, lw=2.2)
        tag(2.5, CY, 1, JC)
        juice_label(0.8, CY - HH - 0.5, 'Juice In', st.cold_stream, 1, ha='left', va='top')
        for i in range(n - 1):
            xa, xb = centers[i] + HW, centers[i + 1] - HW
            arr(xa, CY, xb, CY, JC, lw=2.2)
            tx = (xa + xb) / 2
            tag(tx, CY, 2 + i, JC)
            juice_label(tx, CY + HH - 1.4, 'Juice Out', st.heaters[i].juice_out,
                        2 + i, va='bottom', detailed=False)
        arr(centers[-1] + HW, CY, DW - 0.5, CY, JC, lw=2.2)
        tag(centers[-1] + 4.0, CY, n + 1, JC)
        juice_label(DW - 0.5, CY + HH + 0.3, 'Hot Juice Out', st.juice_out,
                    n + 1, ha='right', va='bottom')

    mode_txt = f' \u2014 {st.mode.title()}' if n > 1 else ''
    lbl(DW / 2, DH - 0.7, f'{st.name}{mode_txt} \u2014 PFD', fs=14, bold=True)

    if save_path:
        fig.savefig(save_path, dpi=300, bbox_inches='tight')
    if show:
        plt.show()
    return fig
