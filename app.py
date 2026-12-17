import pandas as pd
import plotly.express as px
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL
import streamlit as st

st.set_page_config(
    page_title="Earthquake Monitoring",
    page_icon="🌍",
    layout="wide",
)

st.title("Global Earthquake Monitoring Dashboard")
st.caption(
    "Pipeline: USGS API → PySpark (Google Colab) → Supabase PostgreSQL → Streamlit Cloud"
)


@st.cache_resource
def get_engine():
    cfg = st.secrets["database"]
    url = URL.create(
        drivername="postgresql+psycopg2",
        username=cfg["user"],
        password=cfg["password"],
        host=cfg["host"],
        port=int(cfg["port"]),
        database=cfg["dbname"],
        query={"sslmode": "require"},
    )
    return create_engine(url, pool_pre_ping=True)


@st.cache_data(ttl=60)
def load_data():
    engine = get_engine()
    with engine.connect() as conn:
        df_clean = pd.read_sql(
            text("SELECT * FROM public.earthquakes_clean ORDER BY event_time DESC"),
            conn,
        )
        df_summary = pd.read_sql(
            text("SELECT * FROM public.earthquakes_summary ORDER BY total_events DESC"),
            conn,
        )
        df_depth = pd.read_sql(
            text(
                "SELECT * FROM public.earthquakes_depth_summary ORDER BY total_events DESC"
            ),
            conn,
        )
    return df_clean, df_summary, df_depth


if st.button("Refresh Data from Supabase"):
    st.cache_data.clear()

df_clean, df_summary, df_depth = load_data()

if "magnitude_category" not in df_clean.columns and "magnitude" in df_clean.columns:
    df_clean["magnitude_category"] = pd.cut(
        df_clean["magnitude"],
        bins=[-float("inf"), 3.0, 4.0, 5.0, float("inf")],
        labels=["Minor", "Light", "Moderate", "Strong"],
        right=False,
    ).astype(str)

if "depth_category" not in df_clean.columns and "depth_km" in df_clean.columns:
    df_clean["depth_category"] = pd.cut(
        df_clean["depth_km"],
        bins=[-float("inf"), 70.0, 300.0, float("inf")],
        labels=["Shallow", "Intermediate", "Deep"],
        right=False,
    ).astype(str)

st.sidebar.header("Filter Data")
min_mag = st.sidebar.slider("Minimum Magnitude", 0.0, 8.0, 0.0, 0.5)

available_categories = ["Minor", "Light", "Moderate", "Strong"]
selected_categories = st.sidebar.multiselect(
    "Magnitude Category",
    options=available_categories,
    default=available_categories,
)

search_place = st.sidebar.text_input("Search Location (e.g., Alaska, Japan)")

filtered = df_clean[df_clean["magnitude"] >= min_mag].copy()
if selected_categories and "magnitude_category" in filtered.columns:
    filtered = filtered[filtered["magnitude_category"].isin(selected_categories)]
if search_place and "place" in filtered.columns:
    filtered = filtered[
        filtered["place"].astype(str).str.contains(search_place, case=False, na=False)
    ]

c1, c2, c3, c4 = st.columns(4)
c1.metric("Total Events", len(filtered))
c2.metric(
    "Average Magnitude",
    f"{filtered['magnitude'].mean():.2f}" if len(filtered) else "0.00",
)
c3.metric(
    "Max Magnitude",
    f"{filtered['magnitude'].max():.2f}" if len(filtered) else "0.00",
)
c4.metric(
    "Tsunami Alerts",
    int(filtered["tsunami"].fillna(0).sum()) if len(filtered) else 0,
)

col_left, col_right = st.columns([1, 1.3])

with col_left:
    st.subheader("Events by Magnitude Category")
    if not df_summary.empty:
        fig_bar = px.bar(
            df_summary,
            x="magnitude_category",
            y="total_events",
            color="magnitude_category",
            text="total_events",
        )
        st.plotly_chart(fig_bar, use_container_width=True)

    st.subheader("Depth Distribution (Shallow / Intermediate / Deep)")
    if not filtered.empty and "depth_category" in filtered.columns:
        depth_counts = (
            filtered.groupby("depth_category", as_index=False)
            .agg(
                total_events=("id", "count"),
                avg_magnitude=("magnitude", "mean"),
            )
        )
        depth_counts["avg_magnitude"] = depth_counts["avg_magnitude"].round(2)
        fig_depth = px.bar(
            depth_counts,
            x="depth_category",
            y="total_events",
            color="depth_category",
            text="total_events",
            hover_data=["avg_magnitude"],
        )
        st.plotly_chart(fig_depth, use_container_width=True)
    elif not df_depth.empty:
        fig_depth = px.bar(
            df_depth,
            x="depth_category",
            y="total_events",
            color="depth_category",
            text="total_events",
        )
        st.plotly_chart(fig_depth, use_container_width=True)

with col_right:
    st.subheader("Earthquake Epicenter Map")
    if len(filtered) > 0 and {"latitude", "longitude"}.issubset(filtered.columns):
        st.map(filtered.rename(columns={"latitude": "lat", "longitude": "lon"}))

st.subheader("Cleaned Earthquake Records")
st.dataframe(filtered, use_container_width=True)