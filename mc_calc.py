import re
import math
import pandas as pd
import streamlit as st

st.set_page_config(page_title="MC Profit Calculator", layout="centered")
st.title("📊 Market Cap Profit & DCA Calculator")

# ---------- Helpers ----------
SUFFIXES = {"k": 1_000, "m": 1_000_000, "b": 1_000_000_000}


def parse_money(x: str, default=0.0) -> float:
    """
    Accepts inputs like: 26k, 1.2M, 31,000, $42,684, ₹50k
    Returns float dollars.
    """
    if x is None:
        return float(default)
    s = str(x).strip().lower().replace(",", "").replace("₹", "").replace("$", "")
    if not s:
        return float(default)
    m = re.match(r"^([+-]?\d*\.?\d+)\s*([kmb])?$", s)
    if m:
        val = float(m.group(1))
        suf = m.group(2)
        if suf:
            val *= SUFFIXES[suf]
        return float(val)
    # fallback: try plain float
    try:
        return float(s)
    except:
        return float(default)


def fmt_money(x: float) -> str:
    return f"${x:,.2f}"


def portfolio_value_at_mc(buys: pd.DataFrame, new_mc: float) -> float:
    """
    Value scales linearly with MC change for each buy.
    For each row: value_i = amount_i * (new_mc / buy_mc_i)
    """
    if buys.empty:
        return 0.0
    # Avoid divide-by-zero
    buys = buys[buys["buy_mc"] > 0]
    return float((buys["amount"] * (new_mc / buys["buy_mc"])).sum())


def invested_total(buys: pd.DataFrame) -> float:
    if buys.empty:
        return 0.0
    return float(buys["amount"].sum())


# ---------- Inputs ----------
st.subheader("🧮 Inputs (accepts 26k, 1.2M, etc.)")

colA, colB = st.columns(2)
buy_mc_str = colA.text_input("Buy MC ($)", value="26k", help="Your entry market cap.")
buy_amt_str = colB.text_input(
    "Buy Amount ($)", value="1000", help="Cash you invested at that entry."
)

colC, colD = st.columns(2)
target_mc_str = colC.text_input(
    "Target MC ($)", value="31k", help="MC to test a specific target."
)
liquidity_str = colD.text_input(
    "Liquidity ($) (optional)", value="23k", help="Used for MC impact estimate."
)

# Parse
buy_mc = parse_money(buy_mc_str, 1.0)
buy_amount = parse_money(buy_amt_str, 0.0)
target_mc = parse_money(target_mc_str, buy_mc)
liquidity = parse_money(liquidity_str, 0.0)

# % changes
st.markdown(
    "**% Changes to preview** (comma-separated) — you can also drag the slider below."
)
pct_str = st.text_input(
    "Examples: -50,-25,-10,10,25,50,100,200", "-50,-25,-10,10,25,50,100,200"
)


def parse_pct_list(s: str):
    out = []
    for part in s.split(","):
        part = part.strip()
        if not part:
            continue
        try:
            out.append(float(part))
        except:
            pass
    return out or [-50, -25, -10, 10, 25, 50, 100, 200]


pct_list = parse_pct_list(pct_str)

slider = st.slider(
    "Quick add a % change", min_value=-90, max_value=400, value=25, step=5
)
if slider not in pct_list:
    pct_list.append(float(slider))

# ---------- Single-Entry Table ----------
st.subheader("📋 Single Entry — Profit/Loss Table")
if buy_mc <= 0 or buy_amount <= 0:
    st.info("Enter a valid **Buy MC** and **Buy Amount** above to see results.")
else:
    rows = []
    for p in sorted(pct_list):
        new_mc = buy_mc * (1 + p / 100)
        final_val = buy_amount * (new_mc / buy_mc)
        profit = final_val - buy_amount
        rows.append(
            {
                "MC Change (%)": p,
                "New MC ($)": round(new_mc, 2),
                "Your Value ($)": round(final_val, 2),
                "Profit/Loss ($)": round(profit, 2),
            }
        )
    df_single = pd.DataFrame(rows)
    st.dataframe(df_single, use_container_width=True)

    # Target MC readout
    target_val = buy_amount * (target_mc / buy_mc) if buy_mc > 0 else 0.0
    target_profit = target_val - buy_amount
    st.success(
        f"🎯 At Target MC {fmt_money(target_mc)} ⇒ Value {fmt_money(target_val)} (Profit {fmt_money(target_profit)})"
    )

# ---------- Liquidity Impact Estimator ----------
st.subheader("🌊 Liquidity Impact (estimator)")
if liquidity > 0 and buy_mc > 0:
    st.caption("Uses rule of thumb: MC increase ≈ Buy × (MC/Liquidity).")
    li_col1, li_col2 = st.columns(2)
    li_buy_str = li_col1.text_input("Simulate Buy ($)", value="500")
    li_buy = parse_money(li_buy_str, 0.0)
    mc_increase = li_buy * (buy_mc / liquidity)
    new_mc_est = buy_mc + mc_increase
    li_col2.metric(
        "Estimated New MC", fmt_money(new_mc_est), f"+{fmt_money(mc_increase)}"
    )
    st.caption(
        "Note: rough estimate; real impact depends on pool curve, fees, and depth."
    )
else:
    st.info("Add **Liquidity** to enable the impact estimate.")

# ---------- DCA / Multiple Buys ----------
st.subheader("🧺 DCA / Multiple Buys")
st.caption("Add multiple entries; value scales linearly with MC per entry.")

if "dca_rows" not in st.session_state:
    st.session_state.dca_rows = pd.DataFrame(
        [
            {"buy_mc_str": "26k", "amount_str": "1000"},
        ]
    )

with st.expander("Edit your buys (add rows, change values)"):
    edited = st.data_editor(
        st.session_state.dca_rows,
        num_rows="dynamic",
        use_container_width=True,
        column_config={
            "buy_mc_str": st.column_config.TextColumn("Buy MC ($)"),
            "amount_str": st.column_config.TextColumn("Amount ($)"),
        },
        key="dca_editor",
    )
    st.session_state.dca_rows = edited


# Build numeric DCA frame
def to_numeric_frame(df_str: pd.DataFrame) -> pd.DataFrame:
    if df_str.empty:
        return pd.DataFrame(columns=["buy_mc", "amount"])
    out = pd.DataFrame()
    out["buy_mc"] = df_str["buy_mc_str"].apply(lambda s: parse_money(s, 0.0))
    out["amount"] = df_str["amount_str"].apply(lambda s: parse_money(s, 0.0))
    out = out[(out["buy_mc"] > 0) & (out["amount"] > 0)]
    return out


dca = to_numeric_frame(st.session_state.dca_rows)

if dca.empty:
    st.info("Add at least one valid DCA row.")
else:
    inv = invested_total(dca)
    pv_target = portfolio_value_at_mc(dca, target_mc)
    st.write(
        f"**Invested:** {fmt_money(inv)}  |  **Value at Target MC {fmt_money(target_mc)}:** {fmt_money(pv_target)}  |  **PnL:** {fmt_money(pv_target - inv)}"
    )

    # Create DCA table across % list
    rows = []
    for p in sorted(pct_list):
        new_mc = buy_mc * (1 + p / 100) if buy_mc > 0 else 0.0
        val = portfolio_value_at_mc(dca, new_mc)
        rows.append(
            {
                "MC Change (%)": p,
                "New MC ($)": round(new_mc, 2),
                "Portfolio Value ($)": round(val, 2),
                "PnL ($)": round(val - inv, 2),
            }
        )
    df_dca = pd.DataFrame(rows)
    st.dataframe(df_dca, use_container_width=True)

    # Target solver: "what MC do I need for +X% portfolio profit?"
    st.markdown("**🎯 Target Solver (DCA-aware)**")
    tgt_pct = st.number_input(
        "Desired portfolio profit % (e.g., 50 = +50%)", value=50.0, step=5.0
    )
    # For DCA, value(new_mc) = sum(amount_i * new_mc / mc_i) = new_mc * sum(amount_i / mc_i)
    # Solve new_mc = invested*(1 + g) / sum(amount_i / mc_i)
    denom = float((dca["amount"] / dca["buy_mc"]).sum()) if not dca.empty else 0.0
    needed_mc = (inv * (1 + tgt_pct / 100)) / denom if denom > 0 else math.nan
    if math.isfinite(needed_mc):
        st.info(
            f"MC required for **+{tgt_pct:.0f}%** portfolio profit: **{fmt_money(needed_mc)}**"
        )
    else:
        st.warning("Cannot solve target MC (check your DCA rows).")

    # Download CSVs
    col_csv1, col_csv2 = st.columns(2)
    if not df_single.empty:
        col_csv1.download_button(
            "⬇️ Download Single-Entry Table (CSV)",
            df_single.to_csv(index=False),
            "single_entry_table.csv",
            "text/csv",
        )
    col_csv2.download_button(
        "⬇️ Download DCA Table (CSV)",
        df_dca.to_csv(index=False),
        "dca_table.csv",
        "text/csv",
    )

st.caption(
    "Tip: you can type `32.9k`, `1.2m`, or `42,000` anywhere. The app parses it automatically."
)
