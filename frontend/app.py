"""Streamlit UI for Electricity Consumption Logger.

Run with:
    streamlit run frontend/app.py
All database operations are performed strictly through the Flask REST API.
"""

from __future__ import annotations

import os
import sys
from datetime import date
from pathlib import Path
from typing import Any

import altair as alt
import pandas as pd
import streamlit as st

# Ensure project root is importable when launched via `streamlit run frontend/app.py`
ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from frontend.api_client import APIError, DEFAULT_API_URL, ElectricityAPIClient

st.set_page_config(
    page_title="Electricity Consumption Logger",
    page_icon="⚡",
    layout="wide",
    initial_sidebar_state="expanded",
)

CUSTOM_CSS = """
<style>
    .block-container {
        padding-top: 1.4rem;
        padding-bottom: 2rem;
    }
    .app-hero {
        background: linear-gradient(120deg, #0F766E 0%, #115E59 55%, #1E3A5F 100%);
        color: #FFFFFF;
        padding: 1.25rem 1.5rem;
        border-radius: 14px;
        margin-bottom: 1.25rem;
        box-shadow: 0 4px 16px rgba(15, 118, 110, 0.14);
    }
    .app-hero h1 {
        margin: 0;
        font-size: 1.65rem;
        font-weight: 700;
        color: #FFFFFF;
        letter-spacing: -0.02em;
    }
    .app-hero p {
        margin: 0.35rem 0 0 0;
        font-size: 0.92rem;
        color: rgba(255, 255, 255, 0.88);
    }
    .kpi-card {
        background: #FFFFFF;
        border: 1px solid #E2E8F0;
        border-radius: 12px;
        padding: 1rem 1.15rem;
        box-shadow: 0 1px 3px rgba(15, 23, 42, 0.04);
    }
    .kpi-label {
        font-size: 0.78rem;
        font-weight: 600;
        color: #64748B;
        text-transform: uppercase;
        letter-spacing: 0.04em;
        margin-bottom: 0.3rem;
    }
    .kpi-value {
        font-size: 1.75rem;
        font-weight: 700;
        color: #0F172A;
        line-height: 1.15;
    }
    .kpi-sub {
        font-size: 0.8rem;
        color: #64748B;
        margin-top: 0.25rem;
    }
    .kpi-accent-teal { border-top: 3px solid #0F766E; }
    .kpi-accent-amber { border-top: 3px solid #D97706; }
    .kpi-accent-blue { border-top: 3px solid #2563EB; }
    .kpi-accent-slate { border-top: 3px solid #475569; }
    .info-banner {
        background: #F0FDFA;
        border: 1px solid #99F6E4;
        border-left: 4px solid #0F766E;
        border-radius: 8px;
        padding: 0.75rem 1rem;
        font-size: 0.88rem;
        color: #115E59;
        margin-bottom: 1rem;
    }
    .record-card {
        background: #FFFFFF;
        border: 1px solid #E2E8F0;
        border-radius: 10px;
        padding: 0.9rem 1.1rem;
        margin-bottom: 0.9rem;
    }
    .badge {
        display: inline-block;
        padding: 0.2rem 0.6rem;
        border-radius: 999px;
        font-size: 0.75rem;
        font-weight: 600;
    }
    .badge-recorded {
        background: #FEF3C7;
        color: #92400E;
        border: 1px solid #FDE68A;
    }
    .badge-billed {
        background: #DCFCE7;
        color: #166534;
        border: 1px solid #BBF7D0;
    }
    .api-pill {
        display: inline-flex;
        align-items: center;
        gap: 0.4rem;
        padding: 0.25rem 0.65rem;
        border-radius: 999px;
        font-size: 0.78rem;
        font-weight: 600;
    }
    .api-online {
        background: #DCFCE7;
        color: #166534;
        border: 1px solid #86EFAC;
    }
    .api-offline {
        background: #FEE2E2;
        color: #991B1B;
        border: 1px solid #FCA5A5;
    }
    .section-title {
        font-size: 1.05rem;
        font-weight: 700;
        color: #0F172A;
        margin: 0.5rem 0 0.65rem 0;
    }
</style>
"""
st.markdown(CUSTOM_CSS, unsafe_allow_html=True)

PAGES = [
    "Dashboard",
    "Meter Readings",
    "Add Reading",
    "Edit / Delete",
]


def get_api_client() -> ElectricityAPIClient:
    api_url = st.session_state.get("api_url", os.environ.get("ELECTRICITY_API_URL", DEFAULT_API_URL))
    return ElectricityAPIClient(api_url)


def show_api_error(exc: APIError) -> None:
    messages = exc.formatted_messages()
    if len(messages) == 1:
        st.error(f"**{exc.message}:** {messages[0]}" if messages[0] != exc.message else messages[0])
    else:
        bullet_list = "\n".join(f"- {msg}" for msg in messages)
        st.error(f"**{exc.message}:**\n{bullet_list}")


def render_kpi_card(label: str, value: str, subtext: str, accent_class: str) -> None:
    st.markdown(
        f"""
        <div class="kpi-card {accent_class}">
            <div class="kpi-label">{label}</div>
            <div class="kpi-value">{value}</div>
            <div class="kpi-sub">{subtext}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_hero(title: str, subtitle: str) -> None:
    st.markdown(
        f"""
        <div class="app-hero">
            <h1>⚡ {title}</h1>
            <p>{subtitle}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_dashboard(client: ElectricityAPIClient) -> None:
    render_hero(
        "Electricity Consumption Logger",
        "Centralized digital tracking for meter readings, billing status, and consumption analytics.",
    )

    try:
        summary = client.get_summary()
    except APIError as exc:
        show_api_error(exc)
        return

    by_status = summary.get("by_status", {})
    recorded_count = int(by_status.get("Recorded", 0))
    billed_count = int(by_status.get("Billed", 0))
    total_readings = int(summary.get("total_readings", 0))
    total_consumed = float(summary.get("total_units_consumed", 0.0))
    consumption_by_status = summary.get("consumption_by_status", {})
    unique_meters = int(summary.get("unique_meters", 0))
    unique_owners = int(summary.get("unique_owners", 0))
    latest_date = summary.get("latest_reading_date") or "—"

    c1, c2, c3, c4, c5 = st.columns(5)
    with c1:
        render_kpi_card("Total Readings", f"{total_readings:,}", f"Latest: {latest_date}", "kpi-accent-teal")
    with c2:
        pct_rec = (recorded_count / total_readings * 100) if total_readings else 0
        render_kpi_card(
            "Recorded",
            f"{recorded_count:,}",
            f"{pct_rec:.1f}% awaiting billing",
            "kpi-accent-amber",
        )
    with c3:
        pct_bill = (billed_count / total_readings * 100) if total_readings else 0
        render_kpi_card(
            "Billed",
            f"{billed_count:,}",
            f"{pct_bill:.1f}% finalized",
            "kpi-accent-blue",
        )
    with c4:
        render_kpi_card(
            "Units Consumed",
            f"{total_consumed:,.1f}",
            f"kWh ({consumption_by_status.get('Billed', 0):,.1f} billed)",
            "kpi-accent-teal",
        )
    with c5:
        render_kpi_card(
            "Active Meters",
            f"{unique_meters:,}",
            f"Across {unique_owners:,} owners",
            "kpi-accent-slate",
        )

    st.write("")
    if total_readings == 0:
        st.info("No meter readings found yet. Navigate to **Add Reading** to record the first entry.")
        return

    chart_col1, chart_col2 = st.columns([1, 1.8])

    with chart_col1:
        st.markdown('<div class="section-title">Records by Status</div>', unsafe_allow_html=True)
        status_df = pd.DataFrame(
            [
                {"Status": "Recorded", "Count": recorded_count},
                {"Status": "Billed", "Count": billed_count},
            ]
        )
        donut = (
            alt.Chart(status_df)
            .mark_arc(innerRadius=58, outerRadius=98, cornerRadius=4)
            .encode(
                theta=alt.Theta(field="Count", type="quantitative"),
                color=alt.Color(
                    field="Status",
                    type="nominal",
                    scale=alt.Scale(domain=["Recorded", "Billed"], range=["#F59E0B", "#0F766E"]),
                    legend=alt.Legend(orient="bottom", title=None),
                ),
                tooltip=["Status:N", "Count:Q"],
            )
            .properties(height=280)
        )
        st.altair_chart(donut, width="stretch")

    with chart_col2:
        st.markdown('<div class="section-title">Monthly Consumption Trend (Δ kWh)</div>', unsafe_allow_html=True)
        trend_data = summary.get("monthly_trend", [])
        if trend_data:
            rows = []
            for row in trend_data:
                rows.append(
                    {
                        "Month": row["month"],
                        "Status": "Recorded",
                        "Consumption (kWh)": row["recorded_consumption"],
                    }
                )
                rows.append(
                    {
                        "Month": row["month"],
                        "Status": "Billed",
                        "Consumption (kWh)": row["billed_consumption"],
                    }
                )
            trend_df = pd.DataFrame(rows)
            bar = (
                alt.Chart(trend_df)
                .mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4)
                .encode(
                    x=alt.X("Month:N", title="Month", axis=alt.Axis(labelAngle=0)),
                    y=alt.Y("Consumption (kWh):Q", title="Units Consumed (kWh)"),
                    color=alt.Color(
                        "Status:N",
                        scale=alt.Scale(domain=["Recorded", "Billed"], range=["#F59E0B", "#0F766E"]),
                        legend=alt.Legend(orient="bottom", title=None),
                    ),
                    tooltip=["Month:N", "Status:N", alt.Tooltip("Consumption (kWh):Q", format=",.2f")],
                )
                .properties(height=280)
            )
            st.altair_chart(bar, width="stretch")
        else:
            st.caption("Monthly trend data will appear once multiple readings are recorded.")

    st.write("")
    st.markdown('<div class="section-title">Meter-wise Overview</div>', unsafe_allow_html=True)
    meter_breakdown = summary.get("meter_breakdown", [])
    if meter_breakdown:
        meter_df = pd.DataFrame(meter_breakdown)
        meter_bar_col, meter_tbl_col = st.columns([1.15, 1.35])
        with meter_bar_col:
            m_chart = (
                alt.Chart(meter_df)
                .mark_bar(color="#0F766E", cornerRadiusEnd=4)
                .encode(
                    y=alt.Y("meter_no:N", sort="-x", title="Meter No"),
                    x=alt.X("total_consumption:Q", title="Total Consumption (kWh)"),
                    tooltip=[
                        alt.Tooltip("meter_no:N", title="Meter No"),
                        alt.Tooltip("owner:N", title="Owner"),
                        alt.Tooltip("total_consumption:Q", title="Total kWh", format=",.2f"),
                        alt.Tooltip("latest_units:Q", title="Latest Reading", format=",.2f"),
                    ],
                )
                .properties(height=max(220, len(meter_df) * 42))
            )
            st.altair_chart(m_chart, width="stretch")
        with meter_tbl_col:
            display_df = meter_df[
                [
                    "meter_no",
                    "owner",
                    "latest_date",
                    "latest_units",
                    "total_consumption",
                    "recorded_count",
                    "billed_count",
                ]
            ].rename(
                columns={
                    "meter_no": "Meter No",
                    "owner": "Owner",
                    "latest_date": "Latest Date",
                    "latest_units": "Latest Units",
                    "total_consumption": "Total Usage (kWh)",
                    "recorded_count": "Recorded",
                    "billed_count": "Billed",
                }
            )
            st.dataframe(
                display_df,
                hide_index=True,
                width="stretch",
                column_config={
                    "Latest Units": st.column_config.NumberColumn(format="%.2f"),
                    "Total Usage (kWh)": st.column_config.NumberColumn(format="%.2f"),
                },
            )


def render_readings_table(client: ElectricityAPIClient) -> None:
    render_hero(
        "Meter Readings Registry",
        "Search, filter by any key field or status, export CSV, and update billing status.",
    )

    with st.expander("Search & Filter Options", expanded=True):
        r1c1, r1c2, r1c3, r1c4 = st.columns([1.6, 1, 1, 0.9])
        with r1c1:
            q = st.text_input("Global Search", placeholder="Search meter, owner, date, units, status...")
        with r1c2:
            meter_filter = st.text_input("Meter No", placeholder="e.g., MTR-1001")
        with r1c3:
            owner_filter = st.text_input("Owner", placeholder="e.g., Sharma")
        with r1c4:
            status_filter = st.selectbox("Status", ["All", "Recorded", "Billed"])

        r2c1, r2c2, r2c3, r2c4, r2c5, r2c6 = st.columns([1, 1, 0.85, 0.85, 1, 0.8])
        with r2c1:
            date_from = st.date_input("Date From", value=None, format="YYYY-MM-DD")
        with r2c2:
            date_to = st.date_input("Date To", value=None, format="YYYY-MM-DD")
        with r2c3:
            min_units = st.text_input("Min Units", placeholder="0")
        with r2c4:
            max_units = st.text_input("Max Units", placeholder="e.g., 5000")
        with r2c5:
            sort_by = st.selectbox(
                "Sort By",
                ["reading_date", "meter_no", "owner", "units", "consumption_delta", "status", "id"],
                format_func=lambda x: {
                    "reading_date": "Reading Date",
                    "meter_no": "Meter No",
                    "owner": "Owner",
                    "units": "Units",
                    "consumption_delta": "Usage (Δ kWh)",
                    "status": "Status",
                    "id": "Record ID",
                }[x],
            )
        with r2c6:
            sort_order = st.selectbox("Order", ["desc", "asc"], format_func=lambda x: "Newest / High" if x == "desc" else "Oldest / Low")

    params: dict[str, Any] = {
        "q": q.strip(),
        "meter_no": meter_filter.strip(),
        "owner": owner_filter.strip(),
        "status": "" if status_filter == "All" else status_filter,
        "date_from": date_from.isoformat() if date_from else "",
        "date_to": date_to.isoformat() if date_to else "",
        "min_units": min_units.strip(),
        "max_units": max_units.strip(),
        "sort_by": sort_by,
        "sort_order": sort_order,
    }

    try:
        resp = client.list_readings(**params)
    except APIError as exc:
        show_api_error(exc)
        return

    readings = resp.get("readings", [])
    count = resp.get("count", len(readings))

    header_col, export_col = st.columns([3, 1])
    with header_col:
        rec_c = sum(1 for r in readings if r["status"] == "Recorded")
        bil_c = sum(1 for r in readings if r["status"] == "Billed")
        st.markdown(
            f"**{count}** matching record(s) &nbsp;·&nbsp; "
            f"<span class='badge badge-recorded'>Recorded: {rec_c}</span> &nbsp; "
            f"<span class='badge badge-billed'>Billed: {bil_c}</span>",
            unsafe_allow_html=True,
        )

    if not readings:
        st.info("No meter readings match the current search and filter criteria.")
        return

    df = pd.DataFrame(readings)
    display_df = df[
        [
            "id",
            "meter_no",
            "owner",
            "reading_date",
            "previous_units",
            "units",
            "consumption_delta",
            "status",
        ]
    ].rename(
        columns={
            "id": "ID",
            "meter_no": "Meter No",
            "owner": "Owner",
            "reading_date": "Reading Date",
            "previous_units": "Prev Units",
            "units": "Current Units",
            "consumption_delta": "Usage (Δ kWh)",
            "status": "Status",
        }
    )

    with export_col:
        csv_bytes = display_df.to_csv(index=False).encode("utf-8")
        st.download_button(
            "Download CSV",
            data=csv_bytes,
            file_name="electricity_readings.csv",
            mime="text/csv",
            width="stretch",
        )

    st.dataframe(
        display_df,
        hide_index=True,
        width="stretch",
        height=400,
        column_config={
            "ID": st.column_config.NumberColumn(format="%d", width="small"),
            "Prev Units": st.column_config.NumberColumn(format="%.2f"),
            "Current Units": st.column_config.NumberColumn(format="%.2f"),
            "Usage (Δ kWh)": st.column_config.NumberColumn(format="%.2f"),
            "Status": st.column_config.TextColumn(width="small"),
        },
    )

    st.divider()
    st.markdown('<div class="section-title">Quick Status Action</div>', unsafe_allow_html=True)
    qa1, qa2, qa3 = st.columns([2.2, 1, 1])
    options = {
        int(r["id"]): f"#{r['id']} — {r['meter_no']} | {r['owner']} | {r['reading_date']} | {r['units']:,.2f} units ({r['status']})"
        for r in readings
    }
    with qa1:
        selected_id = st.selectbox("Select a reading", options=list(options.keys()), format_func=lambda k: options[k])
    selected_row = next(r for r in readings if int(r["id"]) == selected_id)
    target_status = "Billed" if selected_row["status"] == "Recorded" else "Recorded"
    with qa2:
        st.write("")
        if st.button(f"Mark as {target_status}", type="primary", width="stretch"):
            try:
                client.update_status(selected_id, target_status)
                st.session_state["flash_message"] = f"Record #{selected_id} updated to **{target_status}**."
                st.rerun()
            except APIError as exc:
                show_api_error(exc)
    with qa3:
        st.write("")
        if st.button("Open in Edit / Delete", width="stretch"):
            st.session_state["edit_target_id"] = selected_id
            st.session_state["pending_nav_page"] = "Edit / Delete"
            st.rerun()


def render_add_reading(client: ElectricityAPIClient) -> None:
    render_hero(
        "Add New Meter Reading",
        "Record a new meter entry with automatic validation and reading sequence enforcement.",
    )

    st.markdown(
        '<div class="info-banner">'
        "<strong>Business Rule:</strong> A new reading cannot be lower than the previous reading "
        "recorded for the same meter number. All fields marked with * are mandatory."
        "</div>",
        unsafe_allow_html=True,
    )

    meters: list[dict[str, Any]] = []
    try:
        meters = client.list_meters().get("meters", [])
    except APIError as exc:
        show_api_error(exc)

    meter_map = {m["meter_no"]: m for m in meters}
    mode = st.radio(
        "Meter Selection",
        ["Existing Meter", "New Meter"],
        horizontal=True,
        label_visibility="collapsed",
    )

    default_meter = ""
    default_owner = ""
    if mode == "Existing Meter" and meters:
        chosen = st.selectbox(
            "Choose Existing Meter",
            options=list(meter_map.keys()),
            format_func=lambda m: (
                f"{m} — {meter_map[m]['owner']} "
                f"(Latest: {meter_map[m]['latest_units']:,.2f} units on {meter_map[m]['latest_reading_date']})"
            ),
        )
        default_meter = chosen
        default_owner = meter_map[chosen]["owner"]
        st.caption(
            f"Previous reading for **{chosen}**: **{meter_map[chosen]['latest_units']:,.2f} units** "
            f"on **{meter_map[chosen]['latest_reading_date']}**. New reading must be >= this value."
        )
    elif mode == "Existing Meter" and not meters:
        st.info("No existing meters yet — switch to **New Meter** to add the first record.")

    with st.form("add_reading_form", clear_on_submit=False):
        c1, c2 = st.columns(2)
        with c1:
            meter_no = st.text_input(
                "Meter No *",
                value=default_meter,
                placeholder="e.g., MTR-1001",
                help="Letters, digits, hyphens (-), underscores (_), or slashes (/). Automatically uppercased.",
            )
            reading_date = st.date_input(
                "Reading Date *",
                value=date.today(),
                format="YYYY-MM-DD",
                help="Cannot be a future date.",
            )
        with c2:
            owner = st.text_input(
                "Owner *",
                value=default_owner,
                placeholder="e.g., Block A - Admin Office",
            )
            units_raw = st.text_input(
                "Units (kWh) *",
                value="",
                placeholder="e.g., 1250.50",
                help="Cumulative meter reading (must be non-negative and >= previous reading).",
            )

        status = st.selectbox("Status *", ["Recorded", "Billed"], index=0)
        submitted = st.form_submit_button("Save Meter Reading", type="primary", width="stretch")

    if submitted:
        # Basic client-side presence check before posting; backend enforces all rules authoritatively
        if units_raw.strip() == "":
            units_payload: Any = ""
        else:
            units_payload = units_raw.strip()

        payload = {
            "meter_no": meter_no,
            "owner": owner,
            "reading_date": reading_date.isoformat() if reading_date else "",
            "units": units_payload,
            "status": status,
        }
        try:
            created = client.create_reading(payload)
            st.success(
                f"Reading **#{created['id']}** saved for **{created['meter_no']}** "
                f"({created['units']:,.2f} units, usage Δ {created['consumption_delta']:,.2f} kWh, "
                f"status: **{created['status']}**)."
            )
        except APIError as exc:
            show_api_error(exc)


def render_edit_delete(client: ElectricityAPIClient) -> None:
    render_hero(
        "Edit or Delete Reading",
        "Update existing records with full sequence validation or remove erroneous entries.",
    )

    try:
        readings = client.list_readings(sort_by="id", sort_order="desc").get("readings", [])
    except APIError as exc:
        show_api_error(exc)
        return

    if not readings:
        st.info("No records available to edit or delete.")
        return

    id_list = [int(r["id"]) for r in readings]
    label_map = {
        int(r["id"]): (
            f"#{r['id']} — {r['meter_no']} | {r['owner']} | {r['reading_date']} | "
            f"{r['units']:,.2f} units | {r['status']}"
        )
        for r in readings
    }

    default_index = 0
    target_id = st.session_state.get("edit_target_id")
    if target_id in id_list:
        default_index = id_list.index(target_id)

    selected_id = st.selectbox(
        "Select Record to Manage",
        options=id_list,
        index=default_index,
        format_func=lambda k: label_map[k],
    )
    st.session_state["edit_target_id"] = selected_id
    record = next(r for r in readings if int(r["id"]) == selected_id)

    badge_cls = "badge-billed" if record["status"] == "Billed" else "badge-recorded"
    prev_text = f"{record['previous_units']:,.2f}" if record["previous_units"] is not None else "None (first reading)"
    st.markdown(
        f"""
        <div class="record-card">
            <strong>Record #{record['id']}</strong> &nbsp;
            <span class="badge {badge_cls}">{record['status']}</span><br/>
            <span style="color:#475569;font-size:0.9rem;">
                Meter: <strong>{record['meter_no']}</strong> &nbsp;|&nbsp;
                Owner: <strong>{record['owner']}</strong> &nbsp;|&nbsp;
                Date: <strong>{record['reading_date']}</strong> &nbsp;|&nbsp;
                Current Units: <strong>{record['units']:,.2f}</strong> &nbsp;|&nbsp;
                Previous Units: <strong>{prev_text}</strong> &nbsp;|&nbsp;
                Usage: <strong>{record['consumption_delta']:,.2f} kWh</strong>
            </span>
        </div>
        """,
        unsafe_allow_html=True,
    )

    tab_edit, tab_delete = st.tabs(["Edit Record", "Delete Record"])

    with tab_edit:
        with st.form(f"edit_form_{selected_id}"):
            c1, c2 = st.columns(2)
            with c1:
                new_meter = st.text_input("Meter No *", value=record["meter_no"])
                new_date = st.date_input(
                    "Reading Date *",
                    value=date.fromisoformat(record["reading_date"]),
                    format="YYYY-MM-DD",
                )
            with c2:
                new_owner = st.text_input("Owner *", value=record["owner"])
                new_units_raw = st.text_input("Units (kWh) *", value=f"{record['units']:.2f}")

            status_idx = 0 if record["status"] == "Recorded" else 1
            new_status = st.selectbox("Status *", ["Recorded", "Billed"], index=status_idx)
            save_clicked = st.form_submit_button("Update Reading", type="primary", width="stretch")

        if save_clicked:
            payload = {
                "meter_no": new_meter,
                "owner": new_owner,
                "reading_date": new_date.isoformat() if new_date else "",
                "units": new_units_raw.strip(),
                "status": new_status,
            }
            try:
                updated = client.update_reading(selected_id, payload)
                st.session_state["flash_message"] = (
                    f"Record **#{updated['id']}** updated successfully "
                    f"({updated['meter_no']}, {updated['units']:,.2f} units, status: **{updated['status']}**)."
                )
                st.rerun()
            except APIError as exc:
                show_api_error(exc)

    with tab_delete:
        st.warning(
            f"Deleting **Record #{record['id']}** ({record['meter_no']} on {record['reading_date']}, "
            f"{record['units']:,.2f} units) is permanent and cannot be undone."
        )
        confirm = st.checkbox(
            f"I confirm I want to permanently delete Record #{record['id']}.",
            key=f"confirm_delete_{selected_id}",
        )
        if st.button(
            f"Delete Record #{record['id']}",
            type="secondary",
            disabled=not confirm,
            width="stretch",
        ):
            try:
                client.delete_reading(selected_id)
                st.session_state.pop("edit_target_id", None)
                st.session_state["flash_message"] = f"Record #{selected_id} deleted successfully."
                st.rerun()
            except APIError as exc:
                show_api_error(exc)


def main() -> None:
    if "pending_nav_page" in st.session_state:
        st.session_state["nav_page"] = st.session_state.pop("pending_nav_page")

    flash = st.session_state.pop("flash_message", None)

    with st.sidebar:
        st.markdown("### ⚡ Consumption Logger")
        st.caption("Digital Meter Reading Portal")
        st.divider()

        page = st.radio("Navigation", PAGES, key="nav_page", label_visibility="collapsed")
        st.divider()

        api_url = st.text_input(
            "REST API URL",
            value=st.session_state.get("api_url", os.environ.get("ELECTRICITY_API_URL", DEFAULT_API_URL)),
            key="api_url",
        )
        client = ElectricityAPIClient(api_url)

        try:
            health = client.health()
            st.markdown(
                f'<span class="api-pill api-online">● API Online · {health.get("total_readings", 0)} records</span>',
                unsafe_allow_html=True,
            )
            st.caption(f"DB via API: `{health.get('database', 'electricity.db')}`")
        except APIError:
            st.markdown(
                '<span class="api-pill api-offline">● API Offline</span>',
                unsafe_allow_html=True,
            )
            st.caption("Run `python -m backend.app` to start the Flask API.")

        st.divider()
        st.caption("Architecture: Streamlit → Flask REST API → SQLite")

    if flash:
        st.success(flash)

    if page == "Dashboard":
        render_dashboard(client)
    elif page == "Meter Readings":
        render_readings_table(client)
    elif page == "Add Reading":
        render_add_reading(client)
    elif page == "Edit / Delete":
        render_edit_delete(client)


if __name__ == "__main__":
    main()
