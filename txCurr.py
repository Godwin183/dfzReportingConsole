
import streamlit as st
import pandas as pd
import numpy as np
from io import BytesIO

st.set_page_config(page_title="TX_CURR Aggregator", layout="wide")

st.title("TX_CURR Aggregator (Standard ART Register → MER Age×Sex)")

st.markdown("**Instructions**: Upload one or more standard ART registers. "
            "The app reads facility details from the first 7 rows and data from row 8.")

as_of = st.date_input("As-of date", help="Used for stamping exports")

uploaded = st.file_uploader("Upload ART register files", type=["xlsx","xls"], accept_multiple_files=True)

# Column mapping (auto-detect with overrides)
with st.expander("Column mapping", expanded=False):
    st.markdown("If your headers differ slightly, adjust here after upload.") 
    col_age = st.text_input("Age column name", value="Age")
    col_sex = st.text_input("Sex column name", value="Sex")
    col_txcurr = st.text_input("TX_CURR flag column name", value="Is on TxCURR")

fine_labels = ["<1","1–4","5–9","10–14","15–19","20–24","25–29","30–34","35–39","40–44","45–49","50–54","55–59","60–64","65+"]
fine_bins = [-np.inf,1,5,10,15,20,25,30,35,40,45,50,55,60,65,np.inf]

def to_bool(x):
    s = str(x).strip().lower()
    return s in {"1","true","yes","y","active","on art"}

def parse_register(file, col_age, col_sex, col_txcurr):
    raw = pd.read_excel(file, sheet_name=0, header=None)
    meta = raw.iloc[:7, :2].copy()
    meta.columns = ["Key","Value"]
    metadata = {}
    for _, r in meta.dropna(how="all").iterrows():
        k = str(r["Key"]).strip() if pd.notna(r["Key"]) else None
        v = str(r["Value"]).strip() if pd.notna(r["Value"]) else None
        if k:
            metadata[k] = v

    header_idx = 7
    cols = raw.iloc[header_idx].astype(str).tolist()
    df = raw.iloc[header_idx+1:].copy()
    df.columns = cols
    df = df.dropna(how="all").reset_index(drop=True)

    # Normalize fields
    tx = df.get(col_txcurr, pd.Series([False]*len(df))).apply(to_bool)
    sex = df.get(col_sex, pd.Series([np.nan]*len(df))).astype(str).str.strip().str.upper()
    sex = sex.replace({"FEMALE":"F","MALE":"M"})
    sex = sex.where(sex.isin(["F","M"]), "Unknown")
    age = pd.to_numeric(df.get(col_age), errors="coerce")

    cur = pd.DataFrame({"Age": age, "Sex": sex})[tx.fillna(False)].copy()
    cur["AgeBand"] = pd.cut(cur["Age"], bins=fine_bins, labels=fine_labels, right=False)

    pivot = pd.pivot_table(cur, index="AgeBand", columns="Sex", values="Age", aggfunc="count", fill_value=0)
    pivot["Total"] = pivot.sum(axis=1)
    pivot.loc["Total"] = pivot.sum()
    return metadata, pivot, df

results = []
if uploaded:
    for f in uploaded:
        meta, pv, df = parse_register(f, col_age, col_sex, col_txcurr)
        fac = meta.get("Facility Name") or meta.get("Facility") or meta.get("Site") or "Unknown Facility"
        st.subheader(f"Facility: {fac}")
        with st.expander("Facility metadata", expanded=False):
            st.write(meta)
        st.dataframe(pv)

        results.append({"Facility": fac, "Pivot": pv})

    # Consolidated export
    if results:
        # Build a wide CSV stacked by facility
        frames = []
        for r in results:
            tmp = r["Pivot"].reset_index().melt(id_vars=["AgeBand"], var_name="Sex", value_name="TX_CURR")
            tmp["Facility"] = r["Facility"]
            frames.append(tmp)
        out = pd.concat(frames, ignore_index=True)

        buf = BytesIO()
        out.to_csv(buf, index=False)
        st.download_button("Download consolidated TX_CURR (Age×Sex) CSV", data=buf.getvalue(), file_name="txcurr_age_sex_consolidated.csv", mime="text/csv")
else:
    st.info("Upload at least one ART register to begin.")
