from __future__ import annotations

from datetime import datetime
from uuid import uuid4

import pandas as pd
import plotly.express as px
import streamlit as st

try:
    from app.database import fetch_transactions, initialize_database, insert_transaction
    from app.scoring import score_transaction
except ModuleNotFoundError:
    from database import fetch_transactions, initialize_database, insert_transaction
    from scoring import score_transaction


st.set_page_config(
    page_title="UPI Fraud Monitoring Dashboard",
    page_icon=":shield:",
    layout="wide",
)


ACCENT = "#0ea5e9"
SUCCESS = "#22c55e"
WARNING = "#f59e0b"
DANGER = "#ef4444"
BG = "#07111f"
CARD = "#0f1b2d"
TEXT = "#e5eefb"
MUTED = "#8aa0bc"


def apply_theme() -> None:
    st.markdown(
        f"""
        <style>
            .stApp {{
                background:
                    radial-gradient(circle at top right, rgba(14, 165, 233, 0.18), transparent 22%),
                    radial-gradient(circle at left bottom, rgba(34, 197, 94, 0.12), transparent 18%),
                    linear-gradient(135deg, #040b14 0%, {BG} 45%, #081729 100%);
                color: {TEXT};
            }}
            [data-testid="stHeader"] {{
                background: rgba(4, 11, 20, 0.25);
            }}
            [data-testid="stSidebar"] {{
                background: linear-gradient(180deg, #09111f 0%, #0f1b2d 100%);
                border-right: 1px solid rgba(138, 160, 188, 0.18);
            }}
            div[data-testid="metric-container"] {{
                background: linear-gradient(180deg, rgba(15, 27, 45, 0.96), rgba(10, 20, 34, 0.96));
                border: 1px solid rgba(138, 160, 188, 0.18);
                border-radius: 20px;
                padding: 18px 16px;
                box-shadow: 0 18px 32px rgba(0, 0, 0, 0.18);
            }}
            div[data-testid="metric-container"] label,
            div[data-testid="metric-container"] div {{
                color: {TEXT};
            }}
            .block-container {{
                padding-top: 2rem;
                padding-bottom: 2rem;
            }}
            .hero-card {{
                background: linear-gradient(135deg, rgba(14, 165, 233, 0.18), rgba(15, 27, 45, 0.95));
                border: 1px solid rgba(125, 211, 252, 0.24);
                border-radius: 28px;
                padding: 26px 28px;
                margin-bottom: 1rem;
                box-shadow: 0 20px 40px rgba(0, 0, 0, 0.22);
            }}
            .hero-title {{
                font-size: 2rem;
                font-weight: 800;
                color: {TEXT};
                margin-bottom: 0.35rem;
            }}
            .hero-subtitle {{
                color: #c6d5e8;
                font-size: 1rem;
                line-height: 1.6;
                max-width: 54rem;
            }}
            .section-card {{
                background: linear-gradient(180deg, rgba(15, 27, 45, 0.98), rgba(9, 17, 31, 0.98));
                border: 1px solid rgba(138, 160, 188, 0.16);
                border-radius: 24px;
                padding: 18px 20px 8px 20px;
                margin-bottom: 1rem;
            }}
            .mini-grid {{
                display: grid;
                grid-template-columns: repeat(3, minmax(0, 1fr));
                gap: 12px;
                margin: 10px 0 6px 0;
            }}
            .mini-card {{
                background: rgba(10, 20, 34, 0.9);
                border: 1px solid rgba(138, 160, 188, 0.14);
                border-radius: 18px;
                padding: 14px 14px 12px 14px;
            }}
            .mini-label {{
                color: {MUTED};
                font-size: 0.84rem;
                margin-bottom: 4px;
            }}
            .mini-value {{
                color: {TEXT};
                font-size: 1.2rem;
                font-weight: 700;
            }}
            .pill-row {{
                display: flex;
                flex-wrap: wrap;
                gap: 8px;
                margin: 12px 0 2px 0;
            }}
            .pill {{
                padding: 7px 11px;
                border-radius: 999px;
                font-size: 0.82rem;
                font-weight: 700;
                letter-spacing: 0.02em;
            }}
            .pill.high {{
                color: #ffd8d8;
                background: rgba(239, 68, 68, 0.18);
                border: 1px solid rgba(239, 68, 68, 0.35);
            }}
            .pill.medium {{
                color: #fde8b5;
                background: rgba(245, 158, 11, 0.18);
                border: 1px solid rgba(245, 158, 11, 0.35);
            }}
            .pill.low {{
                color: #d0f5de;
                background: rgba(34, 197, 94, 0.18);
                border: 1px solid rgba(34, 197, 94, 0.35);
            }}
            .alert-item {{
                background: rgba(10, 20, 34, 0.94);
                border: 1px solid rgba(138, 160, 188, 0.14);
                border-left: 4px solid {DANGER};
                border-radius: 18px;
                padding: 14px 14px 12px 14px;
                margin-bottom: 10px;
            }}
            .alert-title {{
                color: {TEXT};
                font-weight: 700;
                margin-bottom: 4px;
            }}
            .alert-meta {{
                color: {MUTED};
                font-size: 0.84rem;
                margin-bottom: 6px;
            }}
            .alert-body {{
                color: #dbe8f8;
                font-size: 0.94rem;
                line-height: 1.55;
            }}
            .stDataFrame, .stPlotlyChart {{
                border-radius: 20px;
                overflow: hidden;
            }}
            h1, h2, h3, p, label {{
                color: {TEXT};
            }}
        </style>
        """,
        unsafe_allow_html=True,
    )


@st.cache_resource
def setup_database() -> bool:
    initialize_database()
    return True


def classify_action(risk_level: str, risk_score: float) -> str:
    if risk_level == "High" or risk_score >= 85:
        return "Block and escalate"
    if risk_level == "Medium":
        return "Step-up verification"
    return "Allow with monitoring"


def severity_color(risk_level: str) -> str:
    return {"High": DANGER, "Medium": WARNING}.get(risk_level, SUCCESS)


def style_plot(fig):
    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font_color=TEXT,
        margin=dict(l=20, r=20, t=40, b=20),
    )
    fig.update_xaxes(gridcolor="rgba(138, 160, 188, 0.14)", zerolinecolor="rgba(138, 160, 188, 0.14)")
    fig.update_yaxes(gridcolor="rgba(138, 160, 188, 0.14)", zerolinecolor="rgba(138, 160, 188, 0.14)")
    return fig


apply_theme()
setup_database()
df = fetch_transactions()

st.markdown(
    """
    <div class="hero-card">
        <div class="hero-title">Blue Team UPI Fraud Defense Console</div>
        <div class="hero-subtitle">
            Live monitoring for suspicious UPI activity, explainable fraud scoring, and fast analyst
            triage for high-risk payment flows. Use the filters and simulation form to demonstrate both
            legitimate and risky transaction behavior in real time.
        </div>
    </div>
    """,
    unsafe_allow_html=True,
)

if df.empty:
    st.warning("No transactions found. Add a transaction from the sidebar to begin.")
    st.stop()

df["timestamp"] = pd.to_datetime(df["timestamp"])
df["date"] = df["timestamp"].dt.date
df["hour"] = df["timestamp"].dt.strftime("%H:00")
df["action"] = df.apply(lambda row: classify_action(row["risk_level"], row["risk_score"]), axis=1)
df["risk_band"] = pd.cut(
    df["risk_score"],
    bins=[0, 30, 60, 85, 100],
    labels=["Stable", "Watchlist", "Escalated", "Critical"],
    include_lowest=True,
)

with st.sidebar:
    st.header("Blue Team Controls")
    st.caption("Filter the command center or inject a new transaction for the live demo.")

    selected_levels = st.multiselect(
        "Risk levels",
        options=["High", "Medium", "Low"],
        default=["High", "Medium", "Low"],
    )
    selected_types = st.multiselect(
        "Transaction types",
        options=sorted(df["transaction_type"].unique().tolist()),
        default=sorted(df["transaction_type"].unique().tolist()),
    )
    date_range = st.date_input(
        "Date range",
        value=(df["date"].min(), df["date"].max()),
        min_value=df["date"].min(),
        max_value=df["date"].max(),
    )
    search_term = st.text_input("Search sender / receiver / transaction ID", value="")

    st.divider()
    st.subheader("Simulate Transaction")

    sender_vpa = st.text_input("Sender VPA", value="customer@upi")
    receiver_vpa = st.text_input("Receiver VPA", value="merchant@upi")
    amount = st.number_input("Amount", min_value=1.0, value=1500.0, step=500.0)
    transaction_type = st.selectbox("Transaction Type", ["P2P", "P2M", "Collect Request"])
    hourly_txn_count = st.slider("Transactions in last hour", min_value=1, max_value=15, value=2)
    device_change = st.checkbox("New Device")
    location_change = st.checkbox("New Location")
    balance_before = st.number_input("Balance Before", min_value=1.0, value=25000.0, step=1000.0)

    if st.button("Score and Save Transaction", use_container_width=True):
        risk_score, risk_level, fraud_flag, risk_reason = score_transaction(
            amount=amount,
            hourly_txn_count=hourly_txn_count,
            device_change=device_change,
            location_change=location_change,
            balance_before=balance_before,
        )

        record = {
            "transaction_id": f"TXN-{uuid4().hex[:8].upper()}",
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "sender_vpa": sender_vpa,
            "receiver_vpa": receiver_vpa,
            "amount": amount,
            "transaction_type": transaction_type,
            "device_change": int(device_change),
            "location_change": int(location_change),
            "hourly_txn_count": hourly_txn_count,
            "balance_before": balance_before,
            "balance_after": max(balance_before - amount, 0),
            "risk_score": risk_score,
            "risk_level": risk_level,
            "fraud_flag": fraud_flag,
            "risk_reason": risk_reason,
        }
        insert_transaction(record)
        st.success(f"Saved with {risk_level} risk score: {risk_score:.1f}")
        st.rerun()

filtered_df = df[df["risk_level"].isin(selected_levels) & df["transaction_type"].isin(selected_types)].copy()

if len(date_range) == 2:
    start_date, end_date = date_range
    filtered_df = filtered_df[
        (filtered_df["date"] >= start_date) & (filtered_df["date"] <= end_date)
    ]

if search_term:
    search_lower = search_term.lower()
    filtered_df = filtered_df[
        filtered_df["transaction_id"].str.lower().str.contains(search_lower)
        | filtered_df["sender_vpa"].str.lower().str.contains(search_lower)
        | filtered_df["receiver_vpa"].str.lower().str.contains(search_lower)
    ]

if filtered_df.empty:
    st.warning("No transactions match the current filters.")
    st.stop()

high_risk_df = filtered_df[filtered_df["risk_level"] == "High"].copy()
medium_risk_df = filtered_df[filtered_df["risk_level"] == "Medium"].copy()
fraud_rate = filtered_df["fraud_flag"].mean() * 100
avg_risk = filtered_df["risk_score"].mean()
velocity_index = filtered_df["hourly_txn_count"].mean()
device_anomaly_rate = filtered_df["device_change"].mean() * 100

col1, col2, col3, col4 = st.columns(4)
col1.metric("Transactions Monitored", f"{len(filtered_df)}")
col2.metric("High-Risk Alerts", f"{len(high_risk_df)}", delta=f"{(len(high_risk_df) / len(filtered_df)) * 100:.1f}% of traffic")
col3.metric("Average Risk Score", f"{avg_risk:.1f}")
col4.metric("Fraud Flag Rate", f"{fraud_rate:.1f}%")

st.markdown(
    f"""
    <div class="mini-grid">
        <div class="mini-card">
            <div class="mini-label">Velocity index</div>
            <div class="mini-value">{velocity_index:.1f} txns / hr</div>
        </div>
        <div class="mini-card">
            <div class="mini-label">New-device anomaly rate</div>
            <div class="mini-value">{device_anomaly_rate:.1f}%</div>
        </div>
        <div class="mini-card">
            <div class="mini-label">Recommended blue-team stance</div>
            <div class="mini-value">Escalate {len(high_risk_df)} cases now</div>
        </div>
    </div>
    """,
    unsafe_allow_html=True,
)

trend_col, distribution_col = st.columns((1.7, 1))

with trend_col:
    st.markdown('<div class="section-card">', unsafe_allow_html=True)
    st.subheader("Risk Trend Over Time")
    hourly_view = (
        filtered_df.assign(window=filtered_df["timestamp"].dt.strftime("%Y-%m-%d %H:00"))
        .groupby("window", as_index=False)
        .agg(avg_risk_score=("risk_score", "mean"), alerts=("fraud_flag", "sum"))
    )
    fig = px.line(
        hourly_view,
        x="window",
        y="avg_risk_score",
        markers=True,
        labels={"window": "Time window", "avg_risk_score": "Average risk score"},
        color_discrete_sequence=[ACCENT],
    )
    fig.add_bar(
        x=hourly_view["window"],
        y=hourly_view["alerts"],
        name="Fraud alerts",
        marker_color="rgba(239, 68, 68, 0.35)",
        yaxis="y2",
    )
    fig.update_layout(
        yaxis2=dict(overlaying="y", side="right", title="Alerts"),
        legend=dict(orientation="h", y=1.08, x=0),
    )
    st.plotly_chart(style_plot(fig), use_container_width=True)
    st.markdown("</div>", unsafe_allow_html=True)

with distribution_col:
    st.markdown('<div class="section-card">', unsafe_allow_html=True)
    st.subheader("Risk Distribution")
    risk_counts = filtered_df["risk_level"].value_counts().reset_index()
    risk_counts.columns = ["risk_level", "count"]
    donut = px.pie(
        risk_counts,
        values="count",
        names="risk_level",
        hole=0.6,
        color="risk_level",
        color_discrete_map={"Low": SUCCESS, "Medium": WARNING, "High": DANGER},
    )
    st.plotly_chart(style_plot(donut), use_container_width=True)
    st.markdown("</div>", unsafe_allow_html=True)

reason_col, exposure_col = st.columns((1.05, 1))

with reason_col:
    st.markdown('<div class="section-card">', unsafe_allow_html=True)
    st.subheader("Fraud Trigger Breakdown")
    reason_df = (
        filtered_df.assign(risk_reason=filtered_df["risk_reason"].str.split(", "))
        .explode("risk_reason")
        .groupby("risk_reason", as_index=False)
        .size()
        .rename(columns={"size": "count"})
        .sort_values("count", ascending=True)
    )
    reason_fig = px.bar(
        reason_df,
        x="count",
        y="risk_reason",
        orientation="h",
        labels={"count": "Mentions", "risk_reason": "Fraud signal"},
        color_discrete_sequence=[ACCENT],
    )
    st.plotly_chart(style_plot(reason_fig), use_container_width=True)
    st.markdown("</div>", unsafe_allow_html=True)

with exposure_col:
    st.markdown('<div class="section-card">', unsafe_allow_html=True)
    st.subheader("Most Exposed Senders")
    sender_df = (
        filtered_df.groupby("sender_vpa", as_index=False)
        .agg(
            avg_risk_score=("risk_score", "mean"),
            total_amount=("amount", "sum"),
            alerts=("fraud_flag", "sum"),
        )
        .sort_values(["avg_risk_score", "alerts"], ascending=False)
        .head(6)
    )
    sender_fig = px.scatter(
        sender_df,
        x="total_amount",
        y="avg_risk_score",
        size="alerts",
        hover_name="sender_vpa",
        labels={
            "total_amount": "Transaction volume",
            "avg_risk_score": "Average risk score",
        },
        color="avg_risk_score",
        color_continuous_scale=["#38bdf8", "#f59e0b", "#ef4444"],
    )
    st.plotly_chart(style_plot(sender_fig), use_container_width=True)
    st.markdown("</div>", unsafe_allow_html=True)

monitor_col, queue_col = st.columns((1.55, 1))

with monitor_col:
    st.markdown('<div class="section-card">', unsafe_allow_html=True)
    st.subheader("Live Transaction Monitor")
    display_df = filtered_df.copy()
    display_df["timestamp"] = display_df["timestamp"].dt.strftime("%Y-%m-%d %H:%M:%S")
    display_df["amount"] = display_df["amount"].map(lambda value: f"Rs {value:,.0f}")
    display_df["risk_score"] = display_df["risk_score"].map(lambda value: f"{value:.1f}")
    st.dataframe(
        display_df[
            [
                "timestamp",
                "transaction_id",
                "sender_vpa",
                "receiver_vpa",
                "amount",
                "transaction_type",
                "risk_score",
                "risk_level",
                "action",
                "risk_reason",
            ]
        ],
        use_container_width=True,
        hide_index=True,
    )
    st.markdown("</div>", unsafe_allow_html=True)

with queue_col:
    st.markdown('<div class="section-card">', unsafe_allow_html=True)
    st.subheader("Priority Fraud Queue")
    if high_risk_df.empty:
        st.info("No high-risk transactions in the queue right now.")
    else:
        for row in high_risk_df.sort_values("risk_score", ascending=False).head(5).itertuples():
            st.markdown(
                f"""
                <div class="alert-item" style="border-left-color: {severity_color(row.risk_level)};">
                    <div class="alert-title">{row.transaction_id} | Rs {row.amount:,.0f}</div>
                    <div class="alert-meta">{row.sender_vpa} to {row.receiver_vpa} | {row.timestamp:%Y-%m-%d %H:%M:%S}</div>
                    <div class="alert-body">
                        Risk score <strong>{row.risk_score:.1f}</strong>. Recommended action:
                        <strong>{classify_action(row.risk_level, row.risk_score)}</strong>.<br/>
                        Triggered by: {row.risk_reason}.
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )
    st.markdown("</div>", unsafe_allow_html=True)

analyst_col, insights_col = st.columns((1.1, 1))

with analyst_col:
    st.markdown('<div class="section-card">', unsafe_allow_html=True)
    st.subheader("Analyst Playbook")
    most_recent = filtered_df.sort_values("timestamp", ascending=False).iloc[0]
    st.markdown(
        f"""
        <div class="pill-row">
            <span class="pill {'high' if len(high_risk_df) else 'low'}">High risk: {len(high_risk_df)}</span>
            <span class="pill {'medium' if len(medium_risk_df) else 'low'}">Medium risk: {len(medium_risk_df)}</span>
            <span class="pill low">Low risk: {len(filtered_df[filtered_df["risk_level"] == "Low"])}</span>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.markdown(
        f"""
        - Focus first on transactions scoring above `75`.
        - Verify any combination of `new device`, `new location`, and `high frequency`.
        - Latest monitored payment: `{most_recent["transaction_id"]}` from `{most_recent["sender_vpa"]}` with score `{most_recent["risk_score"]:.1f}`.
        - Suggested control for medium-risk cases: step-up authentication or beneficiary confirmation.
        """
    )
    st.markdown("</div>", unsafe_allow_html=True)

with insights_col:
    st.markdown('<div class="section-card">', unsafe_allow_html=True)
    st.subheader("Model and Rule Insights")
    baseline_precision = 0.84
    baseline_recall = 0.78
    ensemble_precision = 0.91
    ensemble_recall = 0.88
    st.markdown(
        f"""
        <div class="mini-grid">
            <div class="mini-card">
                <div class="mini-label">Baseline precision</div>
                <div class="mini-value">{baseline_precision:.2f}</div>
            </div>
            <div class="mini-card">
                <div class="mini-label">Ensemble precision target</div>
                <div class="mini-value">{ensemble_precision:.2f}</div>
            </div>
            <div class="mini-card">
                <div class="mini-label">Ensemble recall target</div>
                <div class="mini-value">{ensemble_recall:.2f}</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    band_counts = filtered_df["risk_band"].value_counts().reindex(
        ["Stable", "Watchlist", "Escalated", "Critical"], fill_value=0
    )
    band_fig = px.bar(
        x=band_counts.index,
        y=band_counts.values,
        labels={"x": "Risk band", "y": "Transactions"},
        color=band_counts.index,
        color_discrete_map={
            "Stable": SUCCESS,
            "Watchlist": "#84cc16",
            "Escalated": WARNING,
            "Critical": DANGER,
        },
    )
    band_fig.update_layout(showlegend=False)
    st.plotly_chart(style_plot(band_fig), use_container_width=True)
    st.markdown("</div>", unsafe_allow_html=True)

st.markdown(
    """
    <div class="section-card">
        <h3 style="margin-top: 0.2rem;">Demo Script</h3>
        <p style="color: #d7e4f3;">
            Start with the KPI cards and risk trend, filter down to high-risk traffic, then inject a new
            suspicious transaction from the sidebar using a high amount, new device, new location, and
            elevated hourly transaction count. The fraud queue will update immediately with the recommended
            analyst action and explanation.
        </p>
    </div>
    """,
    unsafe_allow_html=True,
)
