"""
dashboard.py - builds the interactive dashboard and the report charts from the cleaned data.

Runs automatically after clean.py (every 3 hours).
Output:
  dashboard/index.html        one self-contained page (works offline, open it in any browser)
  dashboard/charts/*.png      the main charts as images for the written report

Unusual prices (flagged by clean.py) are left out of all calculations.
"""

import html
from datetime import datetime, timezone
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
import plotly.graph_objects as go
import plotly.offline

ROOT = Path(__file__).resolve().parent.parent
CLEAN = ROOT / "data" / "clean"
OUT = ROOT / "dashboard"
CHARTS = OUT / "charts"

CITIES = ["Paris", "Madrid", "Lisboa", "Berlin", "Wien"]
CITY_LABEL = {"Paris": "Paris", "Madrid": "Madrid", "Lisboa": "Lisbon", "Berlin": "Berlin", "Wien": "Vienna"}
CITY_COLOR = {"Paris": "#2a6fdb", "Madrid": "#e0a100", "Lisboa": "#1a9e77", "Berlin": "#555555", "Wien": "#d1495b"}
CAT_COLOR = {"major": "#1f3b73", "discount": "#e07a1f", "supermarket": "#2a9d5c",
             "independent": "#8c8c8c", "unknown": "#cccccc"}
CATEGORIES = ["major", "discount", "supermarket", "independent"]
TANK = 50   # litres
WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
LAYOUT = dict(template="plotly_white", font=dict(family="Segoe UI, Arial, sans-serif", size=13),
              margin=dict(l=60, r=30, t=60, b=50))


# ----------------------------------------------------------------- data
def load():
    df = pd.read_csv(CLEAN / "diesel_clean.csv", dtype={"station_id": str})
    df = df[~df["unusual_price"]].copy()
    df["city_label"] = df["city"].map(CITY_LABEL)
    df["slot_hour"] = df["local_slot"].str[:2].astype(int)
    # Days on which a capital has all 8 snapshots ("full days")
    slots = df.groupby(["city", "local_date"])["snapshot_slot_utc"].nunique()
    full = set(slots[slots >= 8].index)
    df["full_day"] = [(c, d) in full for c, d in zip(df["city"], df["local_date"])]
    return df


def station_means(df):
    return df.groupby(["city", "station_id", "brand", "brand_category"])["price_eur"].mean().reset_index()


# ----------------------------------------------------------------- analysis blocks
def city_levels(df):
    st = station_means(df)
    fig = go.Figure()
    for c in CITIES:
        s = st[st["city"] == c]
        fig.add_box(y=s["price_eur"], name=CITY_LABEL[c], marker_color=CITY_COLOR[c],
                    boxpoints="all", jitter=0.4, pointpos=0, marker_size=4,
                    hovertext=s["brand"], hoverinfo="y+text")
    fig.update_layout(title="Diesel price per station (average over the period)",
                      yaxis_title="EUR per litre", showlegend=False, **LAYOUT)
    return fig, st.groupby("city")["price_eur"].agg(["mean", "min", "max", "count"])


def daily_trend(df):
    d = df.groupby(["city", "local_date"])["price_eur"].mean().reset_index()
    fig = go.Figure()
    for c in CITIES:
        s = d[d["city"] == c]
        fig.add_scatter(x=s["local_date"], y=s["price_eur"], mode="lines+markers",
                        name=CITY_LABEL[c], line_color=CITY_COLOR[c])
    fig.update_layout(title="Average diesel price per day", yaxis_title="EUR per litre",
                      xaxis_title="Date (local)", **LAYOUT)
    return fig, d


def brand_gaps(df):
    """Brand average minus city average, in cents per litre (station averages)."""
    st = station_means(df)
    city_mean = st.groupby("city")["price_eur"].mean()
    b = st.groupby(["city", "brand", "brand_category"]).agg(
        price=("price_eur", "mean"), stations=("station_id", "count")).reset_index()
    b["gap_cents"] = (b["price"] - b["city"].map(city_mean)) * 100
    return b, city_mean


def brand_chart(b):
    fig = go.Figure()
    buttons = []
    for i, c in enumerate(CITIES):
        s = b[(b["city"] == c) & (b["stations"] >= 2) & (b["brand"] != "Unknown")].sort_values("gap_cents")
        fig.add_bar(x=s["gap_cents"], y=s["brand"], orientation="h", visible=(i == 0),
                    marker_color=[CAT_COLOR.get(k, "#999") for k in s["brand_category"]],
                    text=[f"{g:+.1f} ct · {p:.3f} € · {n} st." for g, p, n in
                          zip(s["gap_cents"], s["price"], s["stations"])],
                    textposition="auto", hovertext=s["brand_category"], name=CITY_LABEL[c])
        buttons.append(dict(label=CITY_LABEL[c], method="update",
                            args=[{"visible": [j == i for j in range(len(CITIES))]},
                                  {"title": f"{CITY_LABEL[c]}: brand price vs city average (cents per litre)"}]))
    fig.update_layout(title=f"{CITY_LABEL[CITIES[0]]}: brand price vs city average (cents per litre)",
                      xaxis_title="cents per litre (negative = cheaper than average)",
                      updatemenus=[dict(buttons=buttons, direction="down", x=1, xanchor="right", y=1.12, yanchor="bottom")],
                      height=560, showlegend=False, **LAYOUT)
    fig.update_layout(margin=dict(l=160, r=30, t=90, b=50))
    return fig


def category_chart(df):
    st = station_means(df)
    city_mean = st.groupby("city")["price_eur"].mean()
    c = st[st["brand_category"].isin(CATEGORIES)].groupby(["city", "brand_category"]).agg(
        price=("price_eur", "mean"), n=("station_id", "count")).reset_index()
    c["gap_cents"] = (c["price"] - c["city"].map(city_mean)) * 100
    fig = go.Figure()
    for cat in CATEGORIES:
        s = c[c["brand_category"] == cat].set_index("city").reindex(CITIES)
        fig.add_bar(x=[CITY_LABEL[x] for x in CITIES], y=s["gap_cents"], name=cat,
                    marker_color=CAT_COLOR[cat],
                    text=[f"{g:+.1f}<br>({int(n)} st.)" if pd.notna(g) else "" for g, n in zip(s["gap_cents"], s["n"])],
                    textposition="outside")
    fig.update_layout(barmode="group", title="Brand category vs city average (cents per litre)",
                      yaxis_title="cents per litre", **LAYOUT)
    return fig, c


def international_chart(b):
    b = b.copy()
    b["group"] = b["brand"].replace({"Aral (BP)": "BP / Aral", "BP": "BP / Aral", "Avanti (OMV)": "OMV / Avanti",
                                     "OMV": "OMV / Avanti"})
    g = b.groupby(["group", "city"]).apply(
        lambda s: pd.Series({"gap": (s["gap_cents"] * s["stations"]).sum() / s["stations"].sum(),
                             "n": s["stations"].sum()}), include_groups=False).reset_index()
    g = g[g["n"] >= 2]                     # a single station is not a brand pattern
    present = g.groupby("group")["city"].nunique()
    brands = present[present >= 2].index
    g = g[g["group"].isin(brands) & (g["group"] != "Unknown")]
    order = g.groupby("group")["gap"].mean().sort_values().index.tolist()
    z = g.pivot(index="group", columns="city", values="gap").reindex(index=order, columns=CITIES)
    n = g.pivot(index="group", columns="city", values="n").reindex(index=order, columns=CITIES)
    text = [[f"{v:+.1f} ct<br>{int(k)} st." if pd.notna(v) else "" for v, k in zip(zr, nr)]
            for zr, nr in zip(z.values, n.values)]
    fig = go.Figure(go.Heatmap(z=z.values, x=[CITY_LABEL[c] for c in CITIES], y=z.index, text=text,
                               texttemplate="%{text}", colorscale="RdYlGn_r", zmid=0,
                               colorbar=dict(title="cents")))
    fig.update_layout(title="International brands: price vs local average (cents per litre)",
                      height=120 + 45 * len(z), **LAYOUT)
    return fig, z


def time_of_day(df):
    """Average deviation of each 3-hour slot from that day's average (full days only)."""
    f = df[df["full_day"]]
    if f.empty:
        return None, None, None
    slot = f.groupby(["city", "local_date", "slot_hour"])["price_eur"].mean().reset_index()
    slot["dev"] = slot["price_eur"] - slot.groupby(["city", "local_date"])["price_eur"].transform("mean")
    t = slot.groupby(["city", "slot_hour"])["dev"].mean().reset_index()
    t["dev_cents"] = t["dev"] * 100
    fig = go.Figure()
    for c in CITIES:
        s = t[t["city"] == c].sort_values("slot_hour")
        fig.add_scatter(x=s["slot_hour"], y=s["dev_cents"], mode="lines+markers", name=CITY_LABEL[c],
                        line_color=CITY_COLOR[c])
    fig.update_layout(title="Price by time of day vs the day's average (cents per litre, full days only)",
                      xaxis=dict(title="local time (hour of snapshot)", tickmode="array",
                                 tickvals=list(range(0, 24, 1)), range=[-0.5, 23.5]),
                      yaxis_title="cents per litre", **LAYOUT)

    ch = f[f["price_changed"]].groupby(["city", "slot_hour"]).size().reset_index(name="changes")
    ch["share"] = ch["changes"] / ch.groupby("city")["changes"].transform("sum") * 100
    fig2 = go.Figure()
    for c in CITIES:
        s = ch[ch["city"] == c].sort_values("slot_hour")
        fig2.add_bar(x=s["slot_hour"], y=s["share"], name=CITY_LABEL[c], marker_color=CITY_COLOR[c])
    fig2.update_layout(barmode="group", title="When do stations change prices? Share of all price changes "
                       "detected at each snapshot (%)", xaxis=dict(title="local time (hour of snapshot)",
                       tickmode="array", tickvals=list(range(0, 24, 1)), range=[-0.5, 23.5]),
                       yaxis_title="% of the city's price changes", **LAYOUT)
    return fig, fig2, t


def weekday_chart(df):
    d = df.groupby(["city", "local_date", "weekday"])["price_eur"].mean().reset_index()
    d["dev"] = (d["price_eur"] - d.groupby("city")["price_eur"].transform("mean")) * 100
    w = d.groupby(["city", "weekday"])["dev"].mean().reset_index()
    fig = go.Figure()
    for c in CITIES:
        s = w[w["city"] == c].set_index("weekday").reindex(WEEKDAYS)
        fig.add_bar(x=WEEKDAYS, y=s["dev"], name=CITY_LABEL[c], marker_color=CITY_COLOR[c])
    fig.update_layout(barmode="group", title="Average price by weekday vs the period average (cents per litre)",
                      yaxis_title="cents per litre", **LAYOUT)
    return fig, sorted(d["weekday"].unique(), key=WEEKDAYS.index)


def dynamics(df):
    full = df[df["full_day"]]
    per_day = full.groupby(["city", "local_date"]).agg(changes=("price_changed", "sum"),
                                                        stations=("station_id", "nunique")).reset_index()
    per_day["per_station"] = per_day["changes"] / per_day["stations"]
    city = per_day.groupby("city")["per_station"].mean().reindex(CITIES)
    cat = full.groupby(["city", "brand_category", "local_date"]).agg(
        changes=("price_changed", "sum"), stations=("station_id", "nunique")).reset_index()
    cat["per_station"] = cat["changes"] / cat["stations"]
    cat = cat.groupby(["city", "brand_category"])["per_station"].mean().reset_index()
    fig = go.Figure()
    for k in CATEGORIES:
        s = cat[cat["brand_category"] == k].set_index("city").reindex(CITIES)
        fig.add_bar(x=[CITY_LABEL[c] for c in CITIES], y=s["per_station"], name=k, marker_color=CAT_COLOR[k])
    fig.add_scatter(x=[CITY_LABEL[c] for c in CITIES], y=city.values, mode="markers+text", name="all stations",
                    marker=dict(symbol="diamond", size=14, color="black"),
                    text=[f"{v:.2f}" if pd.notna(v) else "" for v in city.values], textposition="top center")
    fig.update_layout(barmode="group", title="How often do prices change? Price changes per station per day "
                      "(visible in 3-hourly snapshots)", yaxis_title="changes per station per day", **LAYOUT)
    return fig, city


def savings(df, tod):
    last = df[df["full_day"]]["local_date"].max() if df["full_day"].any() else df["local_date"].max()
    rows = []
    for c in CITIES:
        s = df[(df["city"] == c) & (df["local_date"] == last)].groupby("station_id")["price_eur"].mean()
        if s.empty:
            continue
        best_slot = worst_slot = slot_saving = None
        if tod is not None and not tod[tod["city"] == c].empty:
            t = tod[tod["city"] == c]
            best_slot = int(t.loc[t["dev"].idxmin(), "slot_hour"])
            worst_slot = int(t.loc[t["dev"].idxmax(), "slot_hour"])
            slot_saving = (t["dev"].max() - t["dev"].min()) * TANK
        rows.append(dict(city=c, cheapest=s.min() * TANK, average=s.mean() * TANK, expensive=s.max() * TANK,
                         saving_vs_avg=(s.mean() - s.min()) * TANK, best_slot=best_slot, worst_slot=worst_slot,
                         slot_saving=slot_saving))
    sv = pd.DataFrame(rows)
    fig = go.Figure()
    for col, name, color in [("cheapest", "cheapest station", "#2a9d5c"), ("average", "average station", "#1f3b73"),
                             ("expensive", "most expensive station", "#d1495b")]:
        fig.add_bar(x=[CITY_LABEL[c] for c in sv["city"]], y=sv[col], name=name, marker_color=color,
                    text=[f"{v:.2f} €" for v in sv[col]], textposition="outside")
    fig.update_layout(barmode="group", title=f"Cost of a {TANK}-litre diesel tank on {last} (EUR)",
                      yaxis_title="EUR", yaxis_range=[0, sv[["expensive"]].max().max() * 1.15], **LAYOUT)
    return fig, sv, last


def quality(df_all):
    log = pd.read_csv(ROOT / "data" / "collection_log.csv")
    log = log[log["run_time_utc"] >= "2026-12-07"]
    runs = log.groupby("country")["status"].value_counts().unstack(fill_value=0)
    clean = pd.read_csv(CLEAN / "cleaning_log.csv")
    st = df_all.groupby("city").agg(snapshots=("snapshot_slot_utc", "nunique"), stations=("station_id", "nunique"),
                                    rows=("price_eur", "size"), unusual=("unusual_price", "sum"))
    known = df_all.drop_duplicates(["city", "station_id"]).groupby("city")["brand"].apply(lambda s: (s != "Unknown").mean() * 100)
    st["brand_known_%"] = known.round(0)
    st = st.reindex(CITIES)
    st.index = [CITY_LABEL[c] for c in st.index]
    return st, runs, clean


# ----------------------------------------------------------------- texts
def insights(levels, b, cat, tod, sv, dyn):
    out = []
    lv = levels.reindex(CITIES)
    cheap, dear = lv["mean"].idxmin(), lv["mean"].idxmax()
    out.append(f"Cheapest capital: <b>{CITY_LABEL[cheap]}</b> ({lv.loc[cheap, 'mean']:.3f} €/L); most expensive: "
               f"<b>{CITY_LABEL[dear]}</b> ({lv.loc[dear, 'mean']:.3f} €/L) – a gap of "
               f"{(lv.loc[dear, 'mean'] - lv.loc[cheap, 'mean']) * 100:.0f} cents per litre, mainly due to taxes.")
    for c in CITIES:
        s = b[(b["city"] == c) & (b["stations"] >= 2) & (b["brand"] != "Unknown")]
        if len(s) >= 2:
            lo, hi = s.loc[s["gap_cents"].idxmin()], s.loc[s["gap_cents"].idxmax()]
            out.append(f"{CITY_LABEL[c]}: cheapest brand <b>{lo['brand']}</b> ({lo['gap_cents']:+.1f} ct vs average), "
                       f"most expensive <b>{hi['brand']}</b> ({hi['gap_cents']:+.1f} ct).")
    if not sv.empty:
        top = sv.loc[sv["saving_vs_avg"].idxmax()]
        out.append(f"Biggest saving from choosing the cheapest station instead of an average one: "
                   f"<b>{CITY_LABEL[top['city']]}</b>, {top['saving_vs_avg']:.2f} € per {TANK}-litre tank.")
    if dyn is not None and dyn.notna().any():
        out.append(f"Most dynamic market: <b>{CITY_LABEL[dyn.idxmax()]}</b> ({dyn.max():.2f} price changes per station "
                   f"per day); least dynamic: <b>{CITY_LABEL[dyn.idxmin()]}</b> ({dyn.min():.2f}).")
    return out


# ----------------------------------------------------------------- PNG charts for the report
def save_pngs(levels_st, d_trend, cat, z, tod, sv):
    CHARTS.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False})

    fig, ax = plt.subplots(figsize=(8, 4.5))
    data = [levels_st[levels_st["city"] == c]["price_eur"] for c in CITIES]
    ax.boxplot(data, tick_labels=[CITY_LABEL[c] for c in CITIES], patch_artist=True,
               boxprops=dict(facecolor="#dfe7f5"))
    ax.set_ylabel("EUR per litre"); ax.set_title("Diesel price per station (average over the period)")
    fig.tight_layout(); fig.savefig(CHARTS / "1_price_by_capital.png", dpi=160); plt.close(fig)

    fig, ax = plt.subplots(figsize=(8, 4.5))
    for c in CITIES:
        s = d_trend[d_trend["city"] == c]
        ax.plot(s["local_date"], s["price_eur"], marker="o", label=CITY_LABEL[c], color=CITY_COLOR[c])
    ax.set_ylabel("EUR per litre"); ax.set_title("Average diesel price per day"); ax.legend(ncol=5, fontsize=8)
    plt.setp(ax.get_xticklabels(), rotation=45, ha="right")
    fig.tight_layout(); fig.savefig(CHARTS / "2_daily_trend.png", dpi=160); plt.close(fig)

    fig, ax = plt.subplots(figsize=(8, 4.5))
    w = 0.2
    for i, k in enumerate(CATEGORIES):
        s = cat[cat["brand_category"] == k].set_index("city").reindex(CITIES)["gap_cents"]
        ax.bar([x + (i - 1.5) * w for x in range(len(CITIES))], s.fillna(0), w, label=k, color=CAT_COLOR[k])
    ax.axhline(0, color="black", lw=0.8); ax.set_xticks(range(len(CITIES)), [CITY_LABEL[c] for c in CITIES])
    ax.set_ylabel("cents per litre vs city average"); ax.set_title("Brand categories vs city average")
    ax.legend(fontsize=8); fig.tight_layout(); fig.savefig(CHARTS / "3_brand_categories.png", dpi=160); plt.close(fig)

    if z is not None and len(z):
        fig, ax = plt.subplots(figsize=(8, 0.6 + 0.45 * len(z)))
        im = ax.imshow(z.values, cmap="RdYlGn_r", vmin=-15, vmax=15, aspect="auto")
        ax.set_xticks(range(len(CITIES)), [CITY_LABEL[c] for c in CITIES]); ax.set_yticks(range(len(z)), z.index)
        for i in range(z.shape[0]):
            for j in range(z.shape[1]):
                v = z.values[i, j]
                if pd.notna(v):
                    ax.text(j, i, f"{v:+.1f}", ha="center", va="center", fontsize=8)
        fig.colorbar(im, label="cents per litre"); ax.set_title("International brands vs local average")
        fig.tight_layout(); fig.savefig(CHARTS / "4_international_brands.png", dpi=160); plt.close(fig)

    if tod is not None:
        fig, ax = plt.subplots(figsize=(8, 4.5))
        for c in CITIES:
            s = tod[tod["city"] == c].sort_values("slot_hour")
            ax.plot(s["slot_hour"], s["dev_cents"], marker="o", label=CITY_LABEL[c], color=CITY_COLOR[c])
        ax.axhline(0, color="black", lw=0.8); ax.set_xticks(range(0, 24, 3))
        ax.set_xlabel("local time"); ax.set_ylabel("cents per litre vs day average")
        ax.set_title("Price by time of day"); ax.legend(ncol=5, fontsize=8)
        fig.tight_layout(); fig.savefig(CHARTS / "5_time_of_day.png", dpi=160); plt.close(fig)

    if not sv.empty:
        fig, ax = plt.subplots(figsize=(8, 4.5))
        x = range(len(sv))
        for i, (col, name, colr) in enumerate([("cheapest", "cheapest", "#2a9d5c"), ("average", "average", "#1f3b73"),
                                               ("expensive", "most expensive", "#d1495b")]):
            ax.bar([k + (i - 1) * 0.27 for k in x], sv[col], 0.27, label=name, color=colr)
        ax.set_xticks(list(x), [CITY_LABEL[c] for c in sv["city"]]); ax.set_ylabel("EUR")
        ax.set_title(f"Cost of a {TANK}-litre tank"); ax.legend(fontsize=8)
        fig.tight_layout(); fig.savefig(CHARTS / "6_tank_cost.png", dpi=160); plt.close(fig)


# ----------------------------------------------------------------- HTML
def fig_html(fig):
    return fig.to_html(full_html=False, include_plotlyjs=False, config={"displaylogo": False, "responsive": True})


def table_html(df, fmt=None):
    return df.to_html(classes="tbl", border=0, float_format=fmt or (lambda v: f"{v:,.3f}"), na_rep="–")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    df_all = pd.read_csv(CLEAN / "diesel_clean.csv", dtype={"station_id": str})
    df = load()

    f_levels, levels = city_levels(df)
    f_trend, d_trend = daily_trend(df)
    b, city_mean = brand_gaps(df)
    f_brand = brand_chart(b)
    f_cat, cat = category_chart(df)
    f_int, z = international_chart(b)
    f_tod, f_change, tod = time_of_day(df)
    f_week, weekdays_seen = weekday_chart(df)
    f_dyn, dyn = dynamics(df)
    f_save, sv, save_day = savings(df, tod)
    q_st, q_runs, q_clean = quality(df_all)
    texts = insights(levels, b, cat, tod, sv, dyn)
    save_pngs(station_means(df), d_trend, cat, z, tod, sv)

    first, last = df["local_date"].min(), df["local_date"].max()
    n_full = df[df["full_day"]].groupby("city")["local_date"].nunique().min() if df["full_day"].any() else 0
    updated = datetime.now(timezone.utc).strftime("%d %b %Y, %H:%M UTC")

    # KPI cards per city
    cards = []
    for c in CITIES:
        s = b[(b["city"] == c) & (b["stations"] >= 2) & (b["brand"] != "Unknown")]
        cheapest = s.loc[s["gap_cents"].idxmin(), "brand"] if len(s) else "–"
        r = sv[sv["city"] == c]
        best = f"{int(r['best_slot'].iloc[0]):02d}:00" if len(r) and pd.notna(r["best_slot"].iloc[0]) else "needs full days"
        saving = f"{r['saving_vs_avg'].iloc[0]:.2f} €" if len(r) else "–"
        cards.append(f"""<div class="card" style="border-top:5px solid {CITY_COLOR[c]}">
          <div class="city">{CITY_LABEL[c]}</div>
          <div class="big">{city_mean[c]:.3f} €/L</div>
          <div class="kv"><span>Cheapest brand</span><b>{html.escape(str(cheapest))}</b></div>
          <div class="kv"><span>Cheapest time</span><b>{best}</b></div>
          <div class="kv"><span>Saving per {TANK} L*</span><b>{saving}</b></div></div>""")

    tabs = [
        ("levels", "1 · Capitals", f"""
          <p class="q">How do diesel prices differ between the five capitals?</p>
          {fig_html(f_levels)}{fig_html(f_trend)}
          <p class="note">Price levels between countries are driven mainly by taxes (energy tax and VAT), so
          compare levels between capitals with care; brand and time comparisons are made within each capital.</p>"""),
        ("brands", "2 · Brands", f"""
          <p class="q">Which brands are cheapest or most expensive in each capital? (choose the capital in the menu;
          brands with at least 2 stations; colour = category)</p>
          {fig_html(f_brand)}{fig_html(f_cat)}"""),
        ("intl", "3 · International brands", f"""
          <p class="q">Do international brands price the same way everywhere? Green = cheaper than the local average,
          red = more expensive.</p>{fig_html(f_int)}"""),
        ("time", "4 · Time of day", f"""
          <p class="q">Does the time of day matter? Based on full days (all 8 snapshots) only.</p>
          {fig_html(f_tod) if f_tod else '<p>Needs at least one full day of data.</p>'}
          {fig_html(f_change) if f_change else ''}
          <p class="note">Snapshots are taken every 3 hours, so a price change is seen at the first snapshot after it
          happened. Austria allows price increases only once a day at 12:00 noon – the Vienna pattern can be checked
          against that rule.</p>"""),
        ("week", "5 · Weekday", f"""<p class="q">Weekday vs weekend?</p>{fig_html(f_week)}
          <p class="note">Weekdays observed so far: {', '.join(weekdays_seen)}. Each weekday is covered only once or
          twice in a 1–2 week collection, so treat differences as indications, not proof.</p>"""),
        ("dyn", "6 · Price changes", f"""<p class="q">How dynamic is each market?</p>{fig_html(f_dyn)}
          <p class="note">Counted at 3-hour snapshots: several changes between two snapshots count as one, so true
          change frequency may be higher. Madrid reports one time stamp per file.</p>"""),
        ("save", "7 · Savings", f"""<p class="q">How much can a driver save?</p>{fig_html(f_save)}
          {table_html(sv.assign(city=sv['city'].map(CITY_LABEL)).set_index('city').rename(columns={
              'cheapest': f'cheapest tank €', 'average': 'average tank €', 'expensive': 'most expensive tank €',
              'saving_vs_avg': 'saving cheapest vs average €', 'best_slot': 'cheapest hour',
              'worst_slot': 'most expensive hour', 'slot_saving': 'timing saving €'}), lambda v: f'{v:,.2f}')}"""),
        ("quality", "8 · Data quality", f"""<p class="q">Is the data complete and reliable?</p>
          <h3>Per capital (scheduled snapshots since 7 Dec 2026)</h3>{table_html(q_st, lambda v: f'{v:,.0f}')}
          <h3>Collection runs (from data/collection_log.csv)</h3>{table_html(q_runs, lambda v: f'{v:,.0f}')}
          <h3>Cleaning steps (from data/clean/cleaning_log.csv)</h3>{q_clean.to_html(classes='tbl', border=0, index=False)}
          <p class="note">Known limitations: Vienna – E-Control shows only the cheapest stations near each search
          point (biased towards cheap stations). Berlin – only aggregated results may be shared (Tankerkönig terms).
          Paris – brands matched from OpenStreetMap by location. Unusual prices (e.g. motorway stations) are flagged
          and left out of all charts.</p>"""),
    ]
    nav = "".join(f'<button class="tab" onclick="show(\'{k}\')" id="b-{k}">{t}</button>' for k, t, _ in tabs)
    sections = "".join(f'<section id="{k}" class="pane">{body}</section>' for k, _, body in tabs)
    bullets = "".join(f"<li>{t}</li>" for t in texts)

    page = f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Diesel prices in five EU capitals – dashboard</title>
<script>{plotly.offline.get_plotlyjs()}</script>
<style>
 body{{font-family:"Segoe UI",Arial,sans-serif;margin:0;background:#f4f6fa;color:#1d2433}}
 header{{background:#1f3b73;color:#fff;padding:22px 32px}} header h1{{margin:0;font-size:24px}}
 header p{{margin:6px 0 0;opacity:.85}} main{{padding:20px 32px;max-width:1300px;margin:auto}}
 .cards{{display:grid;grid-template-columns:repeat(5,1fr);gap:14px}}
 .card{{background:#fff;border-radius:8px;padding:14px;box-shadow:0 1px 3px rgba(0,0,0,.08)}}
 .city{{font-weight:600;color:#555}} .big{{font-size:26px;font-weight:700;margin:6px 0 10px}}
 .kv{{display:flex;justify-content:space-between;font-size:13px;margin:3px 0}} .kv span{{color:#666}}
 .box{{background:#fff;border-radius:8px;padding:12px 20px;margin:16px 0;box-shadow:0 1px 3px rgba(0,0,0,.08)}}
 .tabs{{display:flex;flex-wrap:wrap;gap:6px;margin:18px 0 0}}
 .tab{{border:0;background:#dfe5f0;padding:9px 14px;border-radius:6px 6px 0 0;cursor:pointer;font-size:14px}}
 .tab.on{{background:#fff;font-weight:600}} .pane{{display:none;background:#fff;padding:18px;border-radius:0 8px 8px 8px}}
 .q{{font-size:16px;font-weight:600}} .note{{color:#555;font-size:13px;background:#f7f7f2;padding:10px;border-radius:6px}}
 .tbl{{border-collapse:collapse;font-size:13px;margin:8px 0 16px}} .tbl th,.tbl td{{padding:5px 10px;border-bottom:1px solid #e3e3e3;text-align:right}}
 .tbl th:first-child,.tbl td:first-child{{text-align:left}} footer{{color:#666;font-size:12px;padding:10px 32px 30px}}
 @media(max-width:900px){{.cards{{grid-template-columns:repeat(2,1fr)}}}}
</style></head><body>
<header><h1>Diesel prices in five EU capitals</h1>
<p>Paris · Madrid · Lisbon · Berlin · Vienna — official station prices every 3 hours, {first} to {last}
({n_full} full day{'s' if n_full != 1 else ''}) · last updated {updated}</p></header>
<main>
<div class="cards">{''.join(cards)}</div>
<p class="note">Average price over the whole period (EUR per litre, unusual prices excluded).
*Saving = average station vs cheapest station for a {TANK}-litre tank on {save_day}. Cheapest time = 3-hour
snapshot with the lowest price compared with the day's average (full days only).</p>
<div class="box"><b>Key findings so far</b> (generated automatically from the data)<ul>{bullets}</ul></div>
<div class="tabs">{nav}</div>{sections}
</main>
<footer>Sources: French Ministry of Economy (Licence Ouverte 2.0) · Spanish Ministry for the Ecological Transition ·
DGEG Portugal · MTS-K via Tankerkönig (CC BY 4.0) · E-Control Spritpreisrechner · brands © OpenStreetMap contributors (ODbL).
Business Programming course project, Option C.</footer>
<script>
function show(k){{document.querySelectorAll('.pane').forEach(p=>p.style.display='none');
document.querySelectorAll('.tab').forEach(b=>b.classList.remove('on'));
document.getElementById(k).style.display='block';document.getElementById('b-'+k).classList.add('on');
window.dispatchEvent(new Event('resize'));}}
show('levels');
</script></body></html>"""
    (OUT / "index.html").write_text(page, encoding="utf-8")
    print(f"Dashboard written: {OUT / 'index.html'} ({(OUT / 'index.html').stat().st_size / 1e6:.1f} MB)")
    for t in texts:
        print(" -", html.unescape(t.replace("<b>", "").replace("</b>", "")))


if __name__ == "__main__":
    main()
