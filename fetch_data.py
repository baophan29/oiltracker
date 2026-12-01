import os, time, sqlite3, requests, pandas as pd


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


def db_is_ok(path=DB):
    """True if the database exists and has both tables with data."""
    if not os.path.exists(path):
        return False
    try:
        con = sqlite3.connect(path)
        n = con.execute("SELECT COUNT(*) FROM production").fetchone()[0]
        con.execute("SELECT COUNT(*) FROM capex").fetchone()
        con.close()
        return n > 0
    except Exception:
        return False


# Remove a broken/empty database left over from an earlier failed download
if os.path.exists(DB) and not db_is_ok():
    os.remove(DB)


def fetch_eia():
    rows, problems = [], []
    if not EIA_KEY:
        raise RuntimeError("EIA_KEY is missing. Add it to Secrets (Streamlit Cloud) "
                           "or .streamlit/secrets.toml (your Mac).")
    for region, sid in EIA_SERIES.items():
        url = f"https://api.eia.gov/v2/seriesid/{sid}?api_key={EIA_KEY}"
        data, reason = None, "no response"
        for attempt in range(4):                      # try up to 4 times
            try:
                r = requests.get(url, timeout=30)
                reason = f"HTTP {r.status_code}"
                data = r.json()["response"]["data"]
                if data:
                    break
            except Exception as e:
                if not reason.startswith("HTTP"):
                    reason = type(e).__name__
            time.sleep(2 * (attempt + 1))             # wait 2s, 4s, 6s before retrying
        if not data:
            print(f"Skipped {region}: {reason}")
            problems.append(f"{region}: {reason}")
            continue
        print(f"Got {region}")
        for d in data:
            rows.append({"region": region, "period": d["period"], "value": d["value"]})
        time.sleep(0.5)                               # be gentle with EIA's server
    return pd.DataFrame(rows), problems


def fetch_capex(tickers):
    rows = []
    try:
        lookup = requests.get("https://www.sec.gov/files/company_tickers.json",
                              headers=HEADERS, timeout=30).json()
        cik = {v["ticker"]: str(v["cik_str"]).zfill(10) for v in lookup.values()}
    except Exception as e:
        print(f"Skipped all capex: {type(e).__name__}")
        cik = {}
    for t in tickers:
        if t not in cik:
            continue
        try:
            url = f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik[t]}.json"
            facts = requests.get(url, headers=HEADERS, timeout=60).json()["facts"]["us-gaap"]
        except Exception as e:
            print(f"Skipped capex {t}: {type(e).__name__}")
            continue
        for tag in ["PaymentsToAcquireOilAndGasPropertyAndEquipment",
                    "PaymentsToAcquirePropertyPlantAndEquipment"]:
            if tag in facts:
                for f in facts[tag]["units"]["USD"]:
                    if f.get("form") in ("10-K", "10-Q"):
                        rows.append({"ticker": t, "end": f["end"], "fy": f["fy"],
                                     "fp": f["fp"], "capex": f["val"]})
                break
        print(f"Got capex {t}")
        time.sleep(0.2)
    return pd.DataFrame(rows, columns=["ticker", "end", "fy", "fp", "capex"]).drop_duplicates()


def update_all():
    prod, problems = fetch_eia()
    if prod.empty:
        raise RuntimeError("EIA returned no data (" + "; ".join(problems) + "). "
                           "Check EIA_KEY, or try again in a few minutes.")
    capex = fetch_capex(["EOG", "DVN", "FANG", "OXY", "COP"])

    # Write to a temporary file first, then swap it in, so a failed
    # download never leaves a broken database behind.
    tmp = DB + ".tmp"
    if os.path.exists(tmp):
        os.remove(tmp)
    con = sqlite3.connect(tmp)
    prod.to_sql("production", con, if_exists="replace", index=False)
    capex.to_sql("capex", con, if_exists="replace", index=False)
    con.close()
    os.replace(tmp, DB)
    print("Data updated")


if __name__ == "__main__":
    update_all()
