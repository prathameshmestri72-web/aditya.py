"""
Streamlit Option OI Simulator
Filename: streamlit_option_oi_simulator.py

What this app does:
- Simulates an illiquid option market where an algorithm posts visible bid/ask (e.g. 20/100),
  steps the price up via self-matches, attracts a human buyer who chases the price, then
  sells into the human at a price (e.g. 20% above fair) and resets visible quotes.
- Displays the simulated trade log, a chart of last-trade price over steps, and a summary
  P&L for the human buyer.
- Lets you tweak parameters and download the trade log CSV for uploading to GitHub.

Requirements (put in requirements.txt for GitHub):
streamlit
pandas
plotly

Run locally:
1. pip install -r requirements.txt
2. streamlit run streamlit_option_oi_simulator.py

License: MIT
"""

import streamlit as st
import pandas as pd
import plotly.express as px
from io import StringIO
from datetime import datetime

st.set_page_config(page_title="Option OI / Algo vs Human Simulator", layout="wide")

# --- Simulation logic -------------------------------------------------

def simulate_algo_vs_human(
    fair_price: float = 40.0,
    algo_bid_visible: float = 20.0,
    algo_ask_visible: float = 100.0,
    human_initial_limit: float = 21.0,
    chase_pct: float = 20.0,
    algo_steps: list | None = None,
    quantity: int = 1,
):
    """Simulate the scenario and return a DataFrame of events/trades.

    Parameters
    ----------
    - fair_price: assumed fair value
    - algo_bid_visible / algo_ask_visible: visible resting quotes
    - human_initial_limit: initial resting buy from normal trader
    - chase_pct: how much above fair the human will chase (percent, e.g. 20)
    - algo_steps: list of prices the algo uses to step the last-trade up
    - quantity: number of contracts per trade (for simplicity we use uniform sizes)
    """
    if algo_steps is None:
        algo_steps = [22, 26, 32, 38, 42]

    trades = []
    step = 0

    # initial state / visible quotes
    trades.append({
        "step": step,
        "timestamp": datetime.utcnow(),
        "actor": "system",
        "action": "initial_quotes",
        "price": None,
        "quantity": 0,
        "note": f"algo_bid={algo_bid_visible}, algo_ask={algo_ask_visible}",
    })

    # human posts resting limit buy
    step += 1
    trades.append({
        "step": step,
        "timestamp": datetime.utcnow(),
        "actor": "human",
        "action": "place_limit_buy",
        "price": human_initial_limit,
        "quantity": quantity,
        "note": "resting buy order (not filled because best ask=algo_ask_visible)",
    })

    last_price = None
    chase_price = fair_price * (1 + chase_pct / 100.0)

    for p in algo_steps:
        step += 1
        trades.append({
            "step": step,
            "timestamp": datetime.utcnow(),
            "actor": "algo",
            "action": "buy_self_match",
            "price": p,
            "quantity": quantity,
            "note": "algo stepping price up",
        })
        last_price = p

        # once price goes above fair, human may chase
        if last_price > fair_price:
            step += 1
            trades.append({
                "step": step,
                "timestamp": datetime.utcnow(),
                "actor": "human",
                "action": "increase_limit_buy (chase)",
                "price": chase_price,
                "quantity": quantity,
                "note": f"human chases price to {chase_pct}% above fair",
            })

            step += 1
            trades.append({
                "step": step,
                "timestamp": datetime.utcnow(),
                "actor": "algo",
                "action": "sell_to_human",
                "price": chase_price,
                "quantity": quantity,
                "note": "algo sells into the chasing buyer and then resets visible quotes",
            })

            last_price = chase_price

            step += 1
            trades.append({
                "step": step,
                "timestamp": datetime.utcnow(),
                "actor": "system",
                "action": "reset_quotes",
                "price": None,
                "quantity": 0,
                "note": f"algo_bid={algo_bid_visible}, algo_ask={algo_ask_visible} (reset)",
            })

            break

    df = pd.DataFrame(trades)
    return df


# --- Streamlit UI -----------------------------------------------------

st.title("Option - Algo vs Human Simulator (OI-style demo)")
st.markdown(
    """
    This interactive demo simulates an illiquid option market where an algorithm posts visible
    bid/ask quotes, steps the market price up through self-matching trades, causes a normal
    buyer to chase the price, and then sells into the chasing buyer. Use the controls to
    change parameters and download the resulting trade log for GitHub or further analysis.
    """
)

with st.sidebar:
    st.header("Simulation parameters")
    fair_price = st.number_input("Fair price", value=40.0, step=1.0)
    algo_bid_visible = st.number_input("Algo visible bid", value=20.0, step=1.0)
    algo_ask_visible = st.number_input("Algo visible ask", value=100.0, step=1.0)
    human_initial_limit = st.number_input("Human initial limit buy", value=21.0, step=1.0)
    chase_pct = st.slider("Human chase (% above fair)", min_value=0, max_value=200, value=20)
    quantity = st.number_input("Quantity per trade", min_value=1, value=1)

    st.markdown("---")
    st.markdown("**Algo stepping prices (comma-separated)**")
    default_steps = "22,26,32,38,42"
    algo_steps_raw = st.text_input("Algo step prices", value=default_steps)

    run_button = st.button("Run simulation")

# parse algo_steps
try:
    algo_steps = [float(x.strip()) for x in algo_steps_raw.split(",") if x.strip()]
    if not algo_steps:
        algo_steps = None
except Exception:
    algo_steps = None

if run_button:
    df = simulate_algo_vs_human(
        fair_price=fair_price,
        algo_bid_visible=algo_bid_visible,
        algo_ask_visible=algo_ask_visible,
        human_initial_limit=human_initial_limit,
        chase_pct=chase_pct,
        algo_steps=algo_steps,
        quantity=quantity,
    )

    # Show dataframe
    st.subheader("Trade / Event log")
    # Convert timestamp column to readable string
    df_display = df.copy()
    df_display["timestamp"] = df_display["timestamp"].dt.strftime("%Y-%m-%d %H:%M:%S UTC")
    st.dataframe(df_display)

    # Compute human P&L if applicable
    human_fill = df[(df["actor"] == "algo") & (df["action"] == "sell_to_human")]
    if not human_fill.empty:
        purchase_price = float(human_fill.iloc[-1]["price"])
        human_pnl = (fair_price - purchase_price) * quantity
        st.metric("Human purchase price", f"{purchase_price:.2f}")
        st.metric("Human mark-to-fair P&L (per contract)", f"{human_pnl:.2f}")
    else:
        st.info("No sale to human occurred in this simulation run.")

    # Price over time chart (plot executed prices only)
    exec_prices = df[~df["price"].isna()].copy()
    if not exec_prices.empty:
        exec_prices_plot = exec_prices.reset_index(drop=True)
        exec_prices_plot["step_label"] = exec_prices_plot["step"].astype(str) + ": " + exec_prices_plot["action"]
        fig = px.line(exec_prices_plot, x="step", y="price", markers=True, title="Executed / Last-trade price over simulation steps")
        fig.update_layout(xaxis_title="Simulation step", yaxis_title="Price")
        st.plotly_chart(fig, use_container_width=True)

    # Download CSV
    csv_buffer = StringIO()
    df.to_csv(csv_buffer, index=False)
    csv_bytes = csv_buffer.getvalue().encode()
    st.download_button("Download trade log (CSV)", data=csv_bytes, file_name="trade_log.csv", mime="text/csv")

    st.markdown("---")
    st.subheader("Notes & next steps")
    st.write(
        "This is a simplified illustrative demo and not a faithful exchange matching engine. You can extend it by:\n"
        "- Adding order sizes, partial fills, and order book depth\n"
        "- Introducing time-based behavior (delays / latencies)\n"
        "- Making the algo strategy configurable (aggressive vs passive)\n"
        "- Adding real historical option data ingestion to compare simulated behavior against real markets\n"
    )

    st.info("To push to GitHub: create a repository, add this file + requirements.txt (streamlit, pandas, plotly), then git add/commit/push.")

else:
    st.info("Adjust parameters in the sidebar and click 'Run simulation' to generate a trade log.")

# Footer
st.markdown("---")
st.caption("Built for demo / educational purposes")
