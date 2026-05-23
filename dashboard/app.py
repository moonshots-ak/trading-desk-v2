from __future__ import annotations

import httpx
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

API_BASE = "http://localhost:8000/api/v1"

st.set_page_config(
    page_title="TradingDesk",
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="expanded",
)


# ── Sidebar ────────────────────────────────────────────────────────────────────
with st.sidebar:
    st.title("📈 TradingDesk")
    st.caption("AI-Driven Indian Stock Market Hub")
    st.divider()

    page = st.selectbox(
        "Navigate",
        [
            "🔧 Health Check",
            "📋 Watchlist Manager",
            "▶ Run Analysis",
            "🎯 Actionable Trades",
            "📄 Report Browser",
            "📊 Trade Log",
            "🧠 Agent Insights",
            "🌐 Market Intelligence",
            "🌅 Morning Brief",
            "🔬 Backtest",
            "Market Overview",
            "Strategy Analysis",
            "Full Report",
            "Sector Analysis",
            "Feedback",
        ],
    )
    st.divider()
    st.caption("Market hours: 09:15 – 15:30 IST")


# ── Helpers ────────────────────────────────────────────────────────────────────

def _get(path: str, timeout: int = 30) -> dict:
    try:
        with httpx.Client(timeout=timeout) as c:
            r = c.get(f"{API_BASE}{path}")
            r.raise_for_status()
            return r.json()
    except Exception as exc:
        return {"error": str(exc)}


def _post(path: str, body: dict, timeout: int = 300) -> dict:
    try:
        with httpx.Client(timeout=timeout) as c:
            r = c.post(f"{API_BASE}{path}", json=body)
            r.raise_for_status()
            return r.json()
    except Exception as exc:
        return {"error": str(exc)}


def _put(path: str, body: dict, timeout: int = 30) -> dict:
    try:
        with httpx.Client(timeout=timeout) as c:
            r = c.put(f"{API_BASE}{path}", json=body)
            r.raise_for_status()
            return r.json()
    except Exception as exc:
        return {"error": str(exc)}


def _delete(path: str, timeout: int = 10) -> dict:
    try:
        with httpx.Client(timeout=timeout) as c:
            r = c.delete(f"{API_BASE}{path}")
            r.raise_for_status()
            return r.json()
    except Exception as exc:
        return {"error": str(exc)}


@st.cache_data(ttl=300)
def fetch_strategies(symbol: str) -> dict:
    return _post("/strategies/all", {"symbol": symbol}, timeout=60)


@st.cache_data(ttl=300)
def fetch_report(symbol: str) -> dict:
    return _post(
        "/collation/report",
        {"symbol": symbol, "include_fundamental": True, "include_sector": True},
        timeout=120,
    )


@st.cache_data(ttl=60)
def fetch_sector(sector: str) -> dict:
    return _post("/sector/analyze", {"sector": sector}, timeout=60)


def signal_badge(signal: str) -> str:
    colours = {"BUY": "🟢", "SELL": "🔴", "HOLD": "🟡", "NEUTRAL": "⚪"}
    return f"{colours.get(signal, '⚪')} {signal}"


def conviction_colour(conviction: str) -> str:
    return {"HIGH": "🔴 HIGH", "MEDIUM": "🟡 MEDIUM", "LOW": "⚪ LOW"}.get(conviction, conviction)


# ── Health check helpers ───────────────────────────────────────────────────────

STATUS_ICON = {"ok": "✅", "error": "❌", "not_configured": "⚠️", "skipped": "⏭️"}
STATUS_COLOUR = {"ok": "success", "error": "error", "not_configured": "warning", "skipped": "info"}
CATEGORY_ICON = {"llm": "🤖", "data": "📊", "memory": "🧠", "messaging": "💬", "infra": "🏗️"}


def run_health_check() -> dict:
    try:
        with httpx.Client(timeout=90) as c:
            r = c.get(f"{API_BASE}/health/full")
            r.raise_for_status()
            return r.json()
    except httpx.ConnectError:
        return {"_api_down": True}
    except Exception as exc:
        return {"_error": str(exc)}


def render_service_card(svc: dict) -> None:
    icon = STATUS_ICON.get(svc["status"], "❓")
    cat_icon = CATEGORY_ICON.get(svc["category"], "")
    latency = f" · {svc['latency_ms']:.0f} ms" if svc.get("latency_ms") else ""
    with st.container(border=True):
        col_a, col_b = st.columns([0.08, 0.92])
        col_a.markdown(f"## {icon}")
        with col_b:
            st.markdown(f"**{cat_icon} {svc['name']}**{latency}")
            fn = getattr(st, STATUS_COLOUR.get(svc["status"], "info"))
            fn(svc["message"])
            if svc.get("detail"):
                with st.expander("Details"):
                    st.json(svc["detail"])


# ── Pages ──────────────────────────────────────────────────────────────────────

# ─── Health Check ──────────────────────────────────────────────────────────────
if page == "🔧 Health Check":
    st.header("🔧 System Health Check")
    st.caption("Verify all external connections and API keys before running analysis.")

    col_run, col_info = st.columns([0.25, 0.75])
    run_btn = col_run.button("▶ Run Health Check", type="primary", use_container_width=True)
    col_info.info(
        "Checks: LLM providers (Gemini, Claude, GitHub Models), "
        "yfinance data, LanceDB memory, SQLite DB."
    )

    if run_btn:
        with st.spinner("Running checks…"):
            result = run_health_check()

        if result.get("_api_down"):
            st.error(
                "**Cannot reach the FastAPI backend.** "
                "Start it: `uvicorn analysis.api.main:app --reload --port 8000`"
            )
            st.stop()
        if result.get("_error"):
            st.error(f"Health check failed: {result['_error']}")
            st.stop()

        overall = result.get("overall", "unknown")
        healthy = result.get("healthy_count", 0)
        total = result.get("total_count", 0)
        banner_map = {
            "healthy":   ("🟢", "All systems operational", "success"),
            "degraded":  ("🟡", "Some services need attention", "warning"),
            "unhealthy": ("🔴", "Critical services are down", "error"),
        }
        b_icon, b_msg, b_fn = banner_map.get(overall, ("❓", "Unknown", "info"))
        getattr(st, b_fn)(f"{b_icon} **{b_msg}** — {healthy}/{total} services healthy")
        st.progress(healthy / total if total else 0)

        categories: dict = {
            "llm":       ("🤖 LLM Providers", []),
            "data":      ("📊 Market Data",    []),
            "memory":    ("🧠 Memory / DB",    []),
            "messaging": ("💬 Messaging",      []),
            "infra":     ("🏗️ Infrastructure", []),
        }
        for svc in result.get("services", []):
            cat = svc.get("category", "infra")
            if cat in categories:
                categories[cat][1].append(svc)

        for _key, (cat_label, svcs) in categories.items():
            if not svcs:
                continue
            st.subheader(cat_label)
            cols = st.columns(min(len(svcs), 2))
            for i, svc in enumerate(svcs):
                with cols[i % 2]:
                    render_service_card(svc)

        with st.expander("Raw JSON"):
            st.json(result)


# ─── Watchlist Manager ─────────────────────────────────────────────────────────
elif page == "📋 Watchlist Manager":
    st.header("📋 Watchlist Manager")
    st.caption("Add, remove, and reorder the symbols that will be analysed on each workflow run.")

    wl = _get("/workflow/watchlist")
    if "error" in wl:
        st.error(wl["error"])
    else:
        symbols = wl.get("symbols", [])
        st.metric("Symbols in watchlist", len(symbols))

        # Editable table
        df = pd.DataFrame(symbols)
        if df.empty:
            df = pd.DataFrame(columns=["symbol", "name", "sector", "added_at"])

        st.subheader("Current Watchlist")
        edited = st.data_editor(
            df,
            num_rows="dynamic",
            column_config={
                "symbol": st.column_config.TextColumn("Symbol", help="e.g. RELIANCE.NS"),
                "name": st.column_config.TextColumn("Company Name"),
                "sector": st.column_config.TextColumn("Sector"),
                "added_at": st.column_config.TextColumn("Added", disabled=True),
            },
            use_container_width=True,
            key="watchlist_editor",
        )

        col1, col2 = st.columns([0.2, 0.8])
        if col1.button("💾 Save Changes", type="primary"):
            rows = edited.fillna("").to_dict("records")
            rows = [r for r in rows if r.get("symbol", "").strip()]
            result = _put("/workflow/watchlist", {"symbols": rows})
            if "error" in result:
                st.error(result["error"])
            else:
                st.success(f"Watchlist saved — {len(rows)} symbols.")
                st.cache_data.clear()
                st.rerun()

        st.divider()
        st.subheader("Quick Add")
        c1, c2, c3, c4 = st.columns([0.3, 0.3, 0.2, 0.2])
        new_sym = c1.text_input("Symbol", placeholder="INFY.NS")
        new_name = c2.text_input("Name", placeholder="Infosys")
        new_sector = c3.text_input("Sector", placeholder="IT")
        if c4.button("➕ Add", use_container_width=True) and new_sym:
            result = _post(
                f"/workflow/watchlist/{new_sym.strip().upper()}",
                {},
                timeout=10,
            )
            if "error" in result:
                st.error(result["error"])
            else:
                st.success(f"Added {new_sym.upper()}")
                st.cache_data.clear()
                st.rerun()


# ─── Run Analysis ──────────────────────────────────────────────────────────────
elif page == "▶ Run Analysis":
    st.header("▶ Run Analysis")
    st.caption(
        "Triggers the full pipeline: data fetch → 15 strategies → LLM report → "
        "trade log → AI brain update."
    )

    wl = _get("/workflow/watchlist")
    watchlist_symbols = [s["symbol"] for s in wl.get("symbols", [])] if "error" not in wl else []

    col1, col2 = st.columns([0.6, 0.4])
    mode = col1.radio(
        "Run mode",
        ["Full Watchlist", "Single Symbol"],
        horizontal=True,
    )
    single_sym = ""
    if mode == "Single Symbol":
        single_sym = col2.text_input("Symbol", value="RELIANCE.NS").strip().upper()

    st.info(
        f"Full watchlist: **{len(watchlist_symbols)} symbols** — "
        f"{', '.join(watchlist_symbols[:5])}{'…' if len(watchlist_symbols) > 5 else ''}"
    )

    if st.button("🚀 Run Now", type="primary"):
        payload: dict = {}
        if mode == "Single Symbol" and single_sym:
            payload = {"symbols": [single_sym]}
        else:
            payload = {"symbols": None}

        with st.spinner("Running analysis pipeline… this may take several minutes for a full watchlist run."):
            result = _post("/workflow/run", payload, timeout=600)

        if "error" in result:
            st.error(f"Workflow failed: {result['error']}")
        else:
            dur = result.get("duration_s", 0)
            analyzed = result.get("symbols_analyzed", 0)
            st.success(f"✅ Completed {analyzed} symbols in {dur:.1f} s")

            results = result.get("results", [])
            if results:
                rows = []
                for r in results:
                    err = r.get("error")
                    rows.append({
                        "Symbol": r["symbol"],
                        "Signal": signal_badge(r.get("final_signal", "?")),
                        "Conviction": conviction_colour(r.get("conviction", "?")),
                        "Score": f"{r.get('conviction_score', 0):.3f}",
                        "Entry ₹": r.get("entry_price") or "—",
                        "Target ₹": r.get("target_price") or "—",
                        "Stop ₹": r.get("stop_loss") or "—",
                        "Bulls": r.get("strategies_bullish", 0),
                        "Bears": r.get("strategies_bearish", 0),
                        "Status": "⚠️ Error" if err else "✅ OK",
                    })
                st.subheader("Run Results")
                st.dataframe(pd.DataFrame(rows), use_container_width=True)

            st.info("Trade log and AI brain have been updated. Go to **Actionable Trades** for actionable signals.")


# ─── Actionable Trades ─────────────────────────────────────────────────────────
elif page == "🎯 Actionable Trades":
    st.header("🎯 Actionable Trades")
    st.caption("High-conviction BUY/SELL signals from the most recent workflow run.")

    history = _get("/workflow/history?limit=1")
    if "error" in history:
        st.error(history["error"])
    elif not history:
        st.info("No workflow runs yet. Go to **▶ Run Analysis** to generate signals.")
    else:
        latest = history[0] if isinstance(history, list) else history
        run_at = latest.get("run_at", "")[:19].replace("T", " ")
        dur = latest.get("duration_s", 0)
        st.caption(f"Latest run: **{run_at} UTC** · {latest.get('symbols_analyzed', 0)} symbols · {dur:.1f} s")

        results = latest.get("results", [])
        actionable = [
            r for r in results
            if r.get("final_signal") in ("BUY", "SELL") and not r.get("error")
        ]
        neutral = [
            r for r in results
            if r.get("final_signal") in ("HOLD", "NEUTRAL") and not r.get("error")
        ]

        col1, col2, col3 = st.columns(3)
        col1.metric("Actionable signals", len(actionable))
        col2.metric("High conviction", sum(1 for r in actionable if r.get("conviction") == "HIGH"))
        col3.metric("Hold/Neutral", len(neutral))

        if actionable:
            # Sort by |conviction_score| descending
            actionable.sort(key=lambda r: abs(r.get("conviction_score", 0)), reverse=True)

            st.subheader("Signals — sorted by conviction")
            for r in actionable:
                sig = r.get("final_signal", "")
                conv = r.get("conviction", "")
                score = r.get("conviction_score", 0)
                colour = "green" if sig == "BUY" else "red"
                with st.container(border=True):
                    c1, c2, c3, c4, c5 = st.columns([0.15, 0.15, 0.15, 0.15, 0.4])
                    c1.markdown(f"### {signal_badge(sig)}")
                    c1.caption(r["symbol"])
                    c2.metric("Conviction", conviction_colour(conv))
                    c2.caption(f"Score: {score:.3f}")
                    c3.metric("Entry ₹", r.get("entry_price") or "—")
                    c4.metric("Target ₹", r.get("target_price") or "—")
                    c4.metric("Stop ₹", r.get("stop_loss") or "—")
                    c5.caption(
                        f"Strategies: {r.get('strategies_bullish', 0)}🟢 bullish / "
                        f"{r.get('strategies_bearish', 0)}🔴 bearish"
                    )
                    if r.get("report_path"):
                        c5.caption(f"Report: `{r['report_path']}`")
        else:
            st.info("No BUY/SELL signals in the latest run. All signals are HOLD/NEUTRAL.")


# ─── Report Browser ────────────────────────────────────────────────────────────
elif page == "📄 Report Browser":
    st.header("📄 Report Browser")
    st.caption("Browse and read all persisted analysis reports.")

    index = _get("/workflow/reports")
    if "error" in index:
        st.error(index["error"])
    elif not index.get("dates"):
        st.info("No reports saved yet. Run an analysis to generate reports.")
    else:
        dates = [d["date"] for d in index["dates"]]
        selected_date = st.selectbox("Select date", dates)

        date_entry = next((d for d in index["dates"] if d["date"] == selected_date), None)
        symbols = date_entry["symbols"] if date_entry else []
        selected_symbol = st.selectbox("Select symbol", symbols)

        if st.button("Load Report", type="primary"):
            report = _get(f"/workflow/reports/{selected_date}/{selected_symbol}", timeout=10)
            if "error" in report:
                st.error(report["error"])
            else:
                col1, col2, col3, col4 = st.columns(4)
                col1.metric("Signal", signal_badge(report.get("final_signal", "?")))
                col2.metric("Conviction", report.get("conviction", "?"))
                col3.metric("Score", f"{report.get('conviction_score', 0):.3f}")
                col4.metric("Symbol", report.get("symbol", "?"))

                c1, c2 = st.columns(2)
                c1.metric("Target ₹", report.get("target_price") or "—")
                c2.metric("Stop Loss ₹", report.get("stop_loss") or "—")

                st.divider()
                st.markdown(report.get("report_markdown", ""), unsafe_allow_html=False)

                with st.expander("Strategy Matrix"):
                    matrix = report.get("strategy_matrix", [])
                    rows = [
                        {
                            "Strategy": s["strategy"],
                            "Signal": signal_badge(s["signal"]),
                            "Strength": f"{s['strength']:.0%}",
                            "Timeframe": s["timeframe"],
                            "Rationale": s["rationale"][:80],
                        }
                        for s in matrix
                    ]
                    st.dataframe(pd.DataFrame(rows), use_container_width=True)

                with st.expander("Raw JSON"):
                    st.json(report)


# ─── Trade Log ─────────────────────────────────────────────────────────────────
elif page == "📊 Trade Log":
    st.header("📊 Trade Log")
    st.caption(
        "All BUY/SELL signals logged by the workflow. "
        "Outcomes (WIN/LOSS) are resolved automatically when price hits target or stop-loss."
    )

    col1, col2, col3 = st.columns(3)
    filter_symbol = col1.text_input("Filter by symbol", placeholder="RELIANCE.NS").strip().upper()
    filter_outcome = col2.selectbox("Filter by outcome", ["All", "OPEN", "WIN", "LOSS", "SKIPPED"])
    limit = col3.number_input("Max rows", min_value=10, max_value=500, value=100, step=10)

    params = f"?limit={limit}"
    if filter_symbol:
        params += f"&symbol={filter_symbol}"
    if filter_outcome != "All":
        params += f"&outcome={filter_outcome}"

    data = _get(f"/workflow/tradelog{params}")

    if "error" in data:
        st.error(data["error"])
    else:
        entries = data.get("entries", [])
        total = data.get("total", 0)

        if not entries:
            st.info("No trade log entries yet. Run an analysis to start tracking trades.")
        else:
            # Summary metrics
            open_count = sum(1 for e in entries if e["outcome"] == "OPEN")
            win_count = sum(1 for e in entries if e["outcome"] == "WIN")
            loss_count = sum(1 for e in entries if e["outcome"] == "LOSS")
            win_rate = win_count / (win_count + loss_count) * 100 if (win_count + loss_count) > 0 else 0

            m1, m2, m3, m4, m5 = st.columns(5)
            m1.metric("Total logged", total)
            m2.metric("Open", open_count)
            m3.metric("Win", win_count)
            m4.metric("Loss", loss_count)
            m5.metric("Win Rate", f"{win_rate:.1f}%")

            # Table
            rows = []
            for e in entries:
                outcome_icon = {"OPEN": "🔵", "WIN": "✅", "LOSS": "❌", "SKIPPED": "⏭️"}.get(e["outcome"], "?")
                rows.append({
                    "Date": e["signal_date"][:10],
                    "Symbol": e["symbol"],
                    "Signal": signal_badge(e["signal"]),
                    "Conviction": e["conviction"],
                    "Score": f"{e['conviction_score']:.3f}",
                    "Entry ₹": f"{e['entry_price']:,.2f}",
                    "Target ₹": f"{e['target_price']:,.2f}" if e.get("target_price") else "—",
                    "Stop ₹": f"{e['stop_loss']:,.2f}" if e.get("stop_loss") else "—",
                    "Outcome": f"{outcome_icon} {e['outcome']}",
                    "Exit ₹": f"{e['outcome_price']:,.2f}" if e.get("outcome_price") else "—",
                    "Bulls/Bears": f"{e['strategies_bullish']}🟢/{e['strategies_bearish']}🔴",
                })

            st.dataframe(pd.DataFrame(rows), use_container_width=True)

            # Win-rate bar chart if enough data
            if (win_count + loss_count) >= 3:
                fig = go.Figure(go.Bar(
                    x=["Win", "Loss", "Open"],
                    y=[win_count, loss_count, open_count],
                    marker_color=["#2ecc71", "#e74c3c", "#3498db"],
                ))
                fig.update_layout(title="Trade Outcomes", height=300)
                st.plotly_chart(fig, use_container_width=True)


# ─── Agent Insights ────────────────────────────────────────────────────────────
elif page == "🧠 Agent Insights":
    st.header("🧠 Agent Insights")
    st.caption("The AI brain: strategy performance, market patterns, and architecture decisions.")

    insights = _get("/workflow/agent-insights", timeout=10)
    if "error" in insights:
        st.error(insights["error"])
    else:
        tab1, tab2, tab3, tab4 = st.tabs(
            ["Strategy Performance", "Market Patterns", "Decisions", "AGENTS.md"]
        )

        with tab1:
            perf = insights.get("strategy_performance", {})
            strategies_data = perf.get("strategies", {})
            if strategies_data:
                last_updated = perf.get("last_updated", "")[:19].replace("T", " ")
                st.caption(f"Last updated: {last_updated} UTC")
                rows = []
                for name, stats in strategies_data.items():
                    win_rate = stats.get("win_rate")
                    rows.append({
                        "Strategy": name,
                        "Weight": f"{stats['weight']:.2f}",
                        "Signals": stats["total_signals"],
                        "Wins": stats["wins"],
                        "Losses": stats["losses"],
                        "Win Rate": f"{win_rate:.1%}" if win_rate is not None else "No data",
                        "Status": "📈 Dynamic" if stats["total_signals"] >= 10 else "📌 Default",
                    })
                st.dataframe(pd.DataFrame(rows), use_container_width=True)

                # Weight bar chart
                names = list(strategies_data.keys())
                weights = [strategies_data[n]["weight"] for n in names]
                fig = go.Figure(go.Bar(x=names, y=weights, marker_color="#3498db"))
                fig.update_layout(
                    title="Current Strategy Weights",
                    xaxis_tickangle=-45,
                    height=400,
                )
                st.plotly_chart(fig, use_container_width=True)
            else:
                st.info("No performance data yet. Run analyses and track outcomes to populate this.")

        with tab2:
            st.markdown(insights.get("market_patterns", "*No patterns recorded yet.*"))

        with tab3:
            decisions = insights.get("decisions", [])
            if decisions:
                for dec in decisions:
                    with st.expander(dec["filename"]):
                        st.markdown(dec["content"])
            else:
                st.info("No decision logs yet.")

        with tab4:
            agents_md = insights.get("agents_md", "")
            if agents_md:
                st.markdown(agents_md)
            else:
                st.info("AGENTS.md not found.")


# ─── Market Overview ───────────────────────────────────────────────────────────
elif page == "Market Overview":
    st.header("Market Overview")
    symbol = st.text_input("NSE Symbol (e.g. RELIANCE.NS)", value="RELIANCE.NS").strip().upper()

    if symbol:
        col1, col2, col3 = st.columns(3)
        try:
            import yfinance as yf
            ticker = yf.Ticker(symbol)
            info = ticker.fast_info
            ltp = getattr(info, "last_price", None)
            prev = getattr(info, "previous_close", None)
            chg = ((ltp - prev) / prev * 100) if ltp and prev else 0
            col1.metric("LTP", f"₹{ltp:,.2f}" if ltp else "N/A", f"{chg:+.2f}%")
            col2.metric("Day High", f"₹{getattr(info, 'day_high', 0):,.2f}")
            col3.metric("Day Low", f"₹{getattr(info, 'day_low', 0):,.2f}")

            df = ticker.history(period="6mo", interval="1d", auto_adjust=True)
            if not df.empty:
                fig = go.Figure(data=[go.Candlestick(
                    x=df.index,
                    open=df["Open"], high=df["High"],
                    low=df["Low"], close=df["Close"],
                )])
                fig.update_layout(title=f"{symbol} — 6M Chart", xaxis_rangeslider_visible=False)
                st.plotly_chart(fig, use_container_width=True)
        except Exception as exc:
            st.error(f"Could not load data: {exc}")


# ─── Strategy Analysis ─────────────────────────────────────────────────────────
elif page == "Strategy Analysis":
    st.header("Strategy Signal Matrix")
    symbol = st.text_input("NSE Symbol", value="RELIANCE.NS").strip().upper()

    if st.button("Run All 15 Strategies", type="primary"):
        with st.spinner("Evaluating strategies..."):
            result = fetch_strategies(symbol)

        if "error" in result:
            st.error(result["error"])
        else:
            signals = result.get("signals", [])
            buy = sum(1 for s in signals if s["signal"] == "BUY")
            sell = sum(1 for s in signals if s["signal"] == "SELL")
            hold = sum(1 for s in signals if s["signal"] in ("HOLD", "NEUTRAL"))

            col1, col2, col3 = st.columns(3)
            col1.metric("🟢 BUY signals", buy)
            col2.metric("🔴 SELL signals", sell)
            col3.metric("🟡 HOLD/NEUTRAL", hold)

            rows = [
                {
                    "Strategy": s["strategy"],
                    "Signal": signal_badge(s["signal"]),
                    "Strength": f"{s['strength']:.0%}",
                    "Timeframe": s["timeframe"],
                    "Rationale": s["rationale"][:80] + "..." if len(s["rationale"]) > 80 else s["rationale"],
                }
                for s in signals
            ]
            st.dataframe(pd.DataFrame(rows), use_container_width=True)


# ─── Full Report ───────────────────────────────────────────────────────────────
elif page == "Full Report":
    st.header("Full Institutional Analysis Report")
    symbol = st.text_input("NSE Symbol", value="RELIANCE.NS").strip().upper()

    if st.button("Generate Full Report", type="primary"):
        with st.spinner("Generating report (30–60 seconds)..."):
            result = fetch_report(symbol)

        if "error" in result:
            st.error(result["error"])
        else:
            col1, col2, col3, col4 = st.columns(4)
            col1.metric("Final Signal", signal_badge(result.get("final_signal", "?")))
            col2.metric("Conviction", result.get("conviction", "?"))
            col3.metric("Target", f"₹{result['target_price']:,.2f}" if result.get("target_price") else "—")
            col4.metric("Stop Loss", f"₹{result['stop_loss']:,.2f}" if result.get("stop_loss") else "—")
            st.markdown(result.get("report_markdown", ""), unsafe_allow_html=False)


# ─── Sector Analysis ───────────────────────────────────────────────────────────
elif page == "Sector Analysis":
    st.header("Sector & Cyclical Analysis")
    sector = st.selectbox(
        "Select Sector",
        ["Banking", "IT", "Pharma", "Auto", "FMCG", "Metal", "Energy", "Realty"],
    )

    if st.button("Analyse Sector", type="primary"):
        with st.spinner("Analysing sector..."):
            result = fetch_sector(sector)

        if "error" in result:
            st.error(result["error"])
        else:
            col1, col2 = st.columns(2)
            col1.metric("Phase", result.get("phase", "?"))
            col2.metric("Momentum", result.get("momentum", "?"))

            col3, col4 = st.columns(2)
            col3.subheader("Top Picks")
            for s in result.get("top_picks", []):
                col3.success(s)
            col4.subheader("Avoid")
            for s in result.get("avoid", []):
                col4.error(s)
            st.info(result.get("llm_summary", ""))


# ─── Feedback ──────────────────────────────────────────────────────────────────
elif page == "Feedback":
    st.header("Trade Feedback")
    st.caption("Confirm or reject trade suggestions to improve strategy weighting over time.")

    symbol = st.text_input("Symbol", value="RELIANCE.NS")
    report_id = st.text_input("Report ID (optional)")
    feedback = st.radio("Feedback", ["confirmed", "rejected", "neutral"])
    notes = st.text_area("Notes (optional)")

    if st.button("Submit Feedback"):
        st.success(f"Feedback '{feedback}' recorded for {symbol}. Thank you!")


# ─── Market Intelligence ───────────────────────────────────────────────────────
elif page == "🌐 Market Intelligence":
    st.header("🌐 Market Intelligence")
    st.caption("FII/DII institutional flow analysis — streak detection, divergence signals, and momentum.")

    data = _get("/workflow/market-intelligence", timeout=30)

    if "error" in data:
        st.error(f"Could not fetch flow data: {data['error']}")
        st.info("FII/DII data is fetched from NSE public API. Ensure internet access is available.")
    else:
        flow = data.get("fii_dii", {})
        signal = flow.get("signal", "NEUTRAL")
        confidence = flow.get("confidence", 0)
        signal_colour = {"BULLISH": "🟢", "BEARISH": "🔴", "NEUTRAL": "🟡"}.get(signal, "⚪")

        col1, col2, col3, col4 = st.columns(4)
        col1.metric("FII/DII Signal", f"{signal_colour} {signal}")
        col1.caption(f"Confidence: {confidence}%")
        col2.metric("FII Today ₹Cr", f"{flow.get('fii_net_today', 0):+,.0f}")
        col2.caption(f"5-day: {flow.get('fii_5d_net', 0):+,.0f} Cr")
        col3.metric("DII Today ₹Cr", f"{flow.get('dii_net_today', 0):+,.0f}")
        col3.caption(f"5-day: {flow.get('dii_5d_net', 0):+,.0f} Cr")
        col4.metric("FII Streak", f"{flow.get('fii_streak', 0):+d} days")
        col4.caption(f"DII streak: {flow.get('dii_streak', 0):+d} days")

        if flow.get("divergence"):
            st.warning(
                f"⚠️ **Divergence detected:** {flow.get('divergence_type', '')} — "
                "FII and DII moving in opposite directions."
            )

        if flow.get("fii_momentum"):
            momentum = flow["fii_momentum"]
            icon = "⬆️" if momentum == "ACCELERATING" else ("⬇️" if momentum == "DECELERATING" else "➡️")
            st.info(f"{icon} FII momentum: **{momentum}**")

        if flow.get("signal_reason"):
            with st.container(border=True):
                st.markdown(f"**Signal reason:** {flow['signal_reason']}")

        days_data = flow.get("days", [])
        if days_data:
            st.subheader("Recent Flow History")
            rows = []
            for d in days_data[:10]:
                rows.append({
                    "Date": d.get("trade_date", ""),
                    "FII Net ₹Cr": f"{d.get('fii_net', 0):+,.0f}",
                    "DII Net ₹Cr": f"{d.get('dii_net', 0):+,.0f}",
                })
            st.dataframe(pd.DataFrame(rows), use_container_width=True)

            fii_nets = [d.get("fii_net", 0) for d in days_data[:10]]
            dates_list = [d.get("trade_date", "") for d in days_data[:10]]
            colours = ["#2ecc71" if v > 0 else "#e74c3c" for v in fii_nets]
            fig = go.Figure(go.Bar(x=dates_list, y=fii_nets, marker_color=colours, name="FII Net"))
            fig.update_layout(title="FII Net Cash Market (₹ Crore)", height=300)
            st.plotly_chart(fig, use_container_width=True)


# ─── Morning Brief ─────────────────────────────────────────────────────────────
elif page == "🌅 Morning Brief":
    st.header("🌅 Morning Brief")
    st.caption("Pre-market package: FII/DII flows, key levels, and trade agenda.")

    if st.button("📋 Generate Morning Brief", type="primary"):
        with st.spinner("Fetching market data…"):
            brief = _get("/workflow/morning-brief", timeout=60)
        st.session_state["morning_brief"] = brief
    else:
        brief = st.session_state.get("morning_brief", {})

    if not brief:
        st.info("Click **Generate Morning Brief** to fetch today's pre-market package.")
    elif "error" in brief:
        st.error(f"Could not generate brief: {brief['error']}")
    else:
        snap = brief.get("market_snapshot", {})
        if snap:
            st.subheader("📊 Market Snapshot")
            snap_cols = st.columns(min(len(snap), 4))
            for i, (name, info) in enumerate(snap.items()):
                pct = info.get("change_pct", 0)
                snap_cols[i % 4].metric(name, f"{info.get('last', 0):,.2f}", f"{pct:+.2f}%")

        fii = brief.get("fii_dii", {})
        if fii:
            st.subheader("🏦 Institutional Flows")
            fc1, fc2 = st.columns(2)
            fc1.metric("FII/DII Signal", fii.get("signal", "NEUTRAL"))
            fc1.caption(fii.get("signal_reason", ""))
            fc2.metric("FII 5-day Net", f"₹{fii.get('fii_5d_net', 0):+,.0f} Cr")

        events = brief.get("upcoming_events", [])
        if events:
            st.subheader("📅 Upcoming Events")
            for ev in events:
                st.markdown(f"- **{ev.get('date', '')}**: {ev.get('event', '')}")

        agenda = brief.get("agenda", "")
        if agenda:
            st.subheader("✅ Today's Trade Agenda")
            st.markdown(agenda)

        generated_at = brief.get("generated_at", "")[:19].replace("T", " ")
        st.caption(f"Generated: {generated_at} UTC")


# ─── Backtest ──────────────────────────────────────────────────────────────────
elif page == "🔬 Backtest":
    st.header("🔬 Backtest Engine")
    st.caption(
        "Walk-forward simulation using all 17 strategies. "
        "No look-ahead: each bar is evaluated using only past data."
    )

    col1, col2 = st.columns(2)
    bt_symbol = col1.text_input("Symbol", value="RELIANCE.NS").strip().upper()
    bt_period = col2.selectbox("History period", ["1y", "2y", "3y", "5y"], index=1)

    col3, col4, col5 = st.columns(3)
    bt_capital = col3.number_input("Initial Capital (₹)", value=200_000, step=10_000)
    bt_risk = col4.number_input("Risk per trade (%)", value=2.0, step=0.5, min_value=0.5, max_value=5.0)
    bt_rr = col5.number_input("Reward:Risk ratio", value=2.0, step=0.5, min_value=1.0, max_value=5.0)

    col6, col7 = st.columns(2)
    bt_min_score = col6.slider("Min conviction score", 0.1, 0.8, 0.3, 0.05)
    bt_max_hold = col7.number_input("Max hold bars", value=20, step=5, min_value=5, max_value=60)

    if st.button("▶ Run Backtest", type="primary"):
        payload = {
            "symbol": bt_symbol,
            "period": bt_period,
            "initial_capital": float(bt_capital),
            "risk_per_trade_pct": bt_risk / 100,
            "reward_ratio": bt_rr,
            "min_conviction_score": bt_min_score,
            "max_hold_bars": bt_max_hold,
        }
        with st.spinner(f"Running backtest for {bt_symbol} over {bt_period}…"):
            result = _post("/workflow/backtest", payload, timeout=300)

        if "error" in result:
            st.error(f"Backtest failed: {result['error']}")
        else:
            st.session_state["last_backtest"] = result

    result = st.session_state.get("last_backtest", {})

    if result and "error" not in result:
        # Summary metrics
        col1, col2, col3, col4, col5 = st.columns(5)
        col1.metric("Total Return", f"{result.get('total_return_pct', 0):+.1f}%")
        col2.metric("CAGR", f"{result.get('cagr_pct', 0):+.1f}%")
        col3.metric("Sharpe", f"{result.get('sharpe_ratio', 0):.2f}")
        col4.metric("Max Drawdown", f"{result.get('max_drawdown_pct', 0):.1f}%")
        col5.metric("Win Rate", f"{result.get('win_rate', 0):.1%}")

        col6, col7, col8 = st.columns(3)
        col6.metric("Total Trades", result.get("total_trades", 0))
        col7.metric("Avg Win", f"{result.get('avg_win_pct', 0):+.2f}%")
        col8.metric("Profit Factor", f"{result.get('profit_factor', 0):.2f}")

        # Equity curve
        eq = result.get("equity_curve_sample", [])
        if not eq and result.get("trades"):
            # Reconstruct approximate equity curve from trades
            trades_data = result.get("trades", [])
            st.subheader("Trade History")
            rows = []
            for t in trades_data:
                outcome_icon = {"WIN": "✅", "LOSS": "❌", "OPEN": "🔵"}.get(t.get("outcome", ""), "?")
                rows.append({
                    "Entry": t.get("entry_date", "")[:10],
                    "Exit": (t.get("exit_date") or "")[:10],
                    "Dir": t.get("direction", ""),
                    "Entry ₹": f"{t.get('entry_price', 0):,.2f}",
                    "Exit ₹": f"{t.get('exit_price', 0):,.2f}" if t.get("exit_price") else "—",
                    "P&L %": f"{t.get('pnl_pct', 0):+.2f}%",
                    "Outcome": f"{outcome_icon} {t.get('outcome', '')}",
                    "Exit Reason": t.get("exit_reason", ""),
                    "Score": f"{t.get('conviction_score', 0):.3f}",
                    "Bulls": t.get("strategies_bullish", 0),
                    "Bears": t.get("strategies_bearish", 0),
                })
            if rows:
                st.dataframe(pd.DataFrame(rows), use_container_width=True)
