"""Streamlit dashboard for risk, sites, tradeoffs, and data quality."""

from pathlib import Path
from datetime import datetime

import pandas as pd
import pydeck as pdk
import streamlit as st

st.set_page_config(page_title="Barranquilla Crash Response", layout="wide")
st.title("Barranquilla crash response optimizer")
st.caption("Severity-weighted response siting from police-reported crashes and OpenStreetMap travel times.")

data_path = Path("data/processed/crashes.parquet")
result_path = Path("data/processed/optimization.json")
if not data_path.exists():
    st.info("Run `make ingest` and `make transform` to populate the dashboard.")
    st.stop()

data = pd.read_parquet(data_path)
blocks = sorted(data["time_block"].dropna().unique().tolist())
block = st.selectbox("Time block", blocks)
view = data[(data.time_block == block) & data.latitude.notna() & data.longitude.notna()]
left, right = st.columns([2, 1])
with left:
    st.subheader("Crash demand locations")
    st.pydeck_chart(pdk.Deck(layers=[pdk.Layer("HeatmapLayer", data=view,
        get_position="[longitude, latitude]", get_weight="weighted_crash_count", radiusPixels=45)],
        initial_view_state=pdk.ViewState(latitude=10.98, longitude=-74.80, zoom=11, pitch=0),
        map_style=None))
with right:
    st.subheader("Data quality")
    st.metric("Rows loaded", f"{len(data):,}")
    st.metric("Geocoding share", f"{data.latitude.notna().mean():.1%}")
    st.metric("Last refresh", datetime.fromtimestamp(data_path.stat().st_mtime).strftime("%Y-%m-%d %H:%M"))
    st.caption("Points are OSM intersections of the two named roads, not exact crash coordinates.")

if result_path.exists():
    import json
    results = json.loads(result_path.read_text(encoding="utf-8"))
    st.subheader("Coverage Pareto curve")
    block_results = pd.DataFrame(results.get(block, []))
    if not block_results.empty:
        st.line_chart(block_results.set_index("p")["objective"])
        chosen = st.selectbox("Sites for p", block_results.p.astype(int).tolist())
        row = block_results[block_results.p == chosen].iloc[0]
        st.write(f"Weighted demand covered: {row.objective:,.1f} ({row.coverage_share:.1%}); LP bound: {row.lp_bound:,.1f}; gap: {row.integrality_gap:.2%}")
        candidates = pd.DataFrame(results.get("_candidate_sites", []))
        if not candidates.empty:
            selected = candidates[candidates.site.isin(row.sites)].copy()
            points = pd.DataFrame(results.get("_demand_points", {}).get(block, []))
            if not points.empty:
                points["covered"] = row.coverage
                points["color"] = points.covered.map({True: [30, 160, 70, 180], False: [140, 140, 140, 100]})
            st.subheader("Covered training demand and selected sites")
            layers = []
            if not points.empty:
                layers.append(pdk.Layer("ScatterplotLayer", data=points,
                    get_position="[longitude, latitude]", get_radius=35, get_fill_color="color", pickable=True))
            layers.append(pdk.Layer("ScatterplotLayer", data=selected,
                get_position="[longitude, latitude]", get_radius=120, get_fill_color=[220, 35, 45, 240],
                pickable=True))
            st.pydeck_chart(pdk.Deck(layers=layers,
                initial_view_state=pdk.ViewState(latitude=10.98, longitude=-74.80, zoom=11), map_style=None))
    validation = results.get("_validation_2025_2026", {}).get(block)
    if validation:
        st.subheader("Out-of-sample comparison (2025–2026)")
        st.dataframe(pd.DataFrame(validation).T, use_container_width=True)
    sensitivity = results.get("_sensitivity", {}).get(block)
    if sensitivity:
        st.subheader("Travel time sensitivity")
        st.line_chart(pd.Series(sensitivity, name="Weighted coverage").rename_axis("T (minutes)"))
    shift = results.get("_shift_solution")
    if shift:
        st.subheader("Shift plan with relocation limit")
        st.caption(f"{shift['relocations']} candidate-site relocations across consecutive blocks")
        st.dataframe(pd.DataFrame([{"time_block": key, "site_indices": value}
                                   for key, value in shift["sites_by_block"].items()]),
                     use_container_width=True)
else:
    st.info("Run `make optimize` to calculate candidate site coverage.")
