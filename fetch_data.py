import os, requests, sqlite3, pandas as pd


def _secret(name, default=""):
    """Read a secret from Streamlit secrets (cloud or .streamlit/secrets.toml) or environment variables."""
    try:
        import streamlit as st
        if name in st.secrets:
            return st.secrets[name]
    except Exception:
        pass
    return os.environ.get(name, default)


EIA_KEY = _secret("EIA_KEY")
DB = "oil.db"
HEADERS = {"User-Agent": _secret("SEC_USER_AGENT", "Quoc Bao Phan baoqphan29@gmail.com")}  # the SEC requires this

# Monthly crude oil production by state (thousand barrels per day)
EIA_SERIES = {
    "US":  "PET.MCRFPUS2.M",
    "TX":  "PET.MCRFPTX2.M",
    "NM":  "PET.MCRFPNM2.M",
    "ND":  "PET.MCRFPND2.M",
    "OK":  "PET.MCRFPOK2.M",
    "CO":  "PET.MCRFPCO2.M",
    "WY":  "PET.MCRFPWY2.M",
    "UT":  "PET.MCRFPUT2.M",
    "LA":  "PET.MCRFPLA2.M",
}


def fetch_eia():
    rows = []
    for region, sid in EIA_SERIES.items():
        url = f"https://api.eia.gov/v2/seriesid/{sid}?api_key={EIA_KEY}"
        try:
            data = requests.get(url, timeout=30).json()["response"]["data"]
        except Exception:
            print(f"Skipped {region}: no data returned")
            continue
        for d in data:
            rows.append({"region": region, "period": d["period"], "value": d["value"]})
    return pd.DataFrame(rows)


def fetch_capex(tickers):
    lookup = requests.get("https://www.sec.gov/files/company_tickers.json",
                          headers=HEADERS, timeout=30).json()
    cik = {v["ticker"]: str(v["cik_str"]).zfill(10) for v in lookup.values()}
    rows = []
    for t in tickers:
        url = f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik[t]}.json"
        facts = requests.get(url, headers=HEADERS, timeout=30).json()["facts"]["us-gaap"]
        for tag in ["PaymentsToAcquireOilAndGasPropertyAndEquipment",
                    "PaymentsToAcquirePropertyPlantAndEquipment"]:
            if tag in facts:
                for f in facts[tag]["units"]["USD"]:
                    if f.get("form") in ("10-K", "10-Q"):
                        rows.append({"ticker": t, "end": f["end"], "fy": f["fy"],
                                     "fp": f["fp"], "capex": f["val"]})
                break
    return pd.DataFrame(rows).drop_duplicates()


def update_all():
    con = sqlite3.connect(DB)
    fetch_eia().to_sql("production", con, if_exists="replace", index=False)
    fetch_capex(["EOG", "DVN", "FANG", "OXY", "COP"]).to_sql("capex", con, if_exists="replace", index=False)
    con.close()
    print("Data updated")


if __name__ == "__main__":
    update_all()
