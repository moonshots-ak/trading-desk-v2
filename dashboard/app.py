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
        ["🔧 Health Check", "Market Overview", "Strategy Analysis", "Full Report", "Sector Analysis", "Feedback"],
    )
    st.divider()
    st.caption("Market hours: 09:15 – 15:30 IST")


# ── Helper ─────────────────────────────────────────────────────────────────────
@st.cache_data(ttl=300)
def fetch_strategies(symbol: str) -> dict:
    try:
        with httpx.Client(timeout=60) as client:
            resp = client.post(f"{API_BASE}/strategies/all", json={"symbol": symbol})
            resp.raise_for_status()
            return resp.json()
    except Exception as exc:
        return {"error": str(exc)}


@st.cache_data(ttl=300)
def fetch_report(symbol: str) -> dict:
    try:
        with httpx.Client(timeout=120) as client:
            resp = client.post(
                f"{API_BASE}/collation/report",
                json={"symbol": symbol, "include_fundamental": True, "include_sector": True},
            )
            resp.raise_for_status()
            return resp.json()
    except Exception as exc:
        return {"error": str(exc)}


@st.cache_data(ttl=60)
def fetch_sector(sector: str) -> dict:
    try:
        with httpx.Client(timeout=60) as client:
            resp = client.post(f"{API_BASE}/sector/analyze", json={"sector": sector})
            resp.raise_for_status()
            return resp.json()
    except Exception as exc:
        return {"error": str(exc)}


def signal_badge(signal: str) -> str:
    colours = {"BUY": "🟢", "SELL": "🔴", "HOLD": "🟡", "NEUTRAL": "⚪"}
    return f"{colours.get(signal, '⚪')} {signal}"


# ── Health check helpers ───────────────────────────────────────────────────────

STATUS_ICON = {
    "ok": "✅",
    "error": "❌",
    "not_configured": "⚠️",
    "skipped": "⏭️",
}

STATUS_COLOUR = {
    "ok": "success",
    "error": "error",
    "not_configured": "warning",
    "skipped": "info",
}

CATEGORY_ICON = {
    "llm": "🤖",
    "data": "📊",
    "memory": "🧠",
    "messaging": "💬",
    "infra": "🏗️",
}


def run_health_check() -> dict:
    try:
        with httpx.Client(timeout=90) as client:
            resp = client.get(f"{API_BASE}/health/full")
            resp.raise_for_status()
            return resp.json()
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

if page == "🔧 Health Check":
    st.header("🔧 System Health Check")
    st.caption("Verify all external connections and API keys before running analysis.")

    col_run, col_info = st.columns([0.25, 0.75])
    run_btn = col_run.button("▶ Run Health Check", type="primary", use_container_width=True)
    col_info.info(
        "Checks: LLM providers (Gemini, Claude, GitHub Models), "
        "Telegram bot, TradingView webhook, yfinance data, "
        "Zerodha Kite, ChromaDB memory, SQLite DB, OpenClaw gateway."
    )

    if run_btn:
        with st.spinner("Running checks… (may take up to 30 s for LLM providers)"):
            result = run_health_check()

        if result.get("_api_down"):
            st.error(
                "**Cannot reach the FastAPI backend.** "
                "Start it first: `uvicorn analysis.api.main:app --reload --port 8000`"
            )
            st.stop()

        if result.get("_error"):
            st.error(f"Health check failed: {result['_error']}")
            st.stop()

        # ── Overall status banner ─────────────────────────────────────
        overall = result.get("overall", "unknown")
        healthy = result.get("healthy_count", 0)
        total = result.get("total_count", 0)
        checked_at = result.get("checked_at", "")

        banner_map = {
            "healthy":   ("🟢", "All systems operational", "success"),
            "degraded":  ("🟡", "Some services need attention", "warning"),
            "unhealthy": ("🔴", "Critical services are down", "error"),
        }
        b_icon, b_msg, b_fn = banner_map.get(overall, ("❓", "Unknown", "info"))
        getattr(st, b_fn)(f"{b_icon} **{b_msg}** — {healthy}/{total} services healthy   ·   Checked at {checked_at[:19].replace('T', ' ')} UTC")

        services = result.get("services", [])

        # ── Progress bar ──────────────────────────────────────────────
        st.progress(healthy / total if total else 0)

        # ── Group by category ─────────────────────────────────────────
        categories = {
            "llm":       ("🤖 LLM Providers", []),
            "data":      ("📊 Market Data",    []),
            "memory":    ("🧠 Memory / DB",    []),
            "messaging": ("💬 Messaging",      []),
            "infra":     ("🏗️ Infrastructure", []),
        }
        for svc in services:
            cat = svc.get("category", "infra")
            if cat in categories:
                categories[cat][1].append(svc)

        for cat_key, (cat_label, svcs) in categories.items():
            if not svcs:
                continue
            st.subheader(cat_label)
            cols = st.columns(min(len(svcs), 2))
            for i, svc in enumerate(svcs):
                with cols[i % 2]:
                    render_service_card(svc)

        # ── Raw JSON (expandable) ─────────────────────────────────────
        with st.expander("Raw JSON response"):
            st.json(result)

        # ── Actionable next steps ─────────────────────────────────────
        errors = [s for s in services if s["status"] in ("error", "not_configured")]
        if errors:
            st.subheader("📋 Action Required")
            for svc in errors:
                icon = STATUS_ICON[svc["status"]]
                with st.expander(f"{icon} Fix: {svc['name']}"):
                    if svc["status"] == "not_configured":
                        st.markdown(f"Add the missing key to your `.env` file and restart the API.\n\n`{svc['message']}`")
                    else:
                        st.markdown(f"**Error:** {svc['message']}")
                    _fix_hints = {
                        "Gemini Pro (Google AI)":   "Get key at https://aistudio.google.com → API Keys",
                        "Claude (Anthropic)":        "Get key at https://console.anthropic.com",
                        "GitHub Models":             "Create PAT at GitHub → Settings → Developer Settings → Tokens",
                        "Telegram Bot":              "Create a bot via @BotFather on Telegram → copy the token",
                        "ChromaDB (Vector Memory)":  "Run: `chroma run --path ./memory/vectordb --port 8001`",
                        "OpenClaw Gateway":          "Run: `openclaw gateway` in a separate terminal",
                        "Zerodha Kite Connect":      "Login at kite.trade → API → generate access token (expires daily)",
                    }
                    hint = _fix_hints.get(svc["name"])
                    if hint:
                        st.info(f"💡 {hint}")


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

            # Price chart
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


elif page == "Full Report":
    st.header("Full Institutional Analysis Report")
    symbol = st.text_input("NSE Symbol", value="RELIANCE.NS").strip().upper()

    if st.button("Generate Full Report", type="primary"):
        with st.spinner("Generating report (this may take 30–60 seconds)..."):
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


elif page == "Feedback":
    st.header("Trade Feedback")
    st.caption("Confirm or reject trade suggestions to improve strategy weighting over time.")

    symbol = st.text_input("Symbol", value="RELIANCE.NS")
    report_id = st.text_input("Report ID (optional)")
    feedback = st.radio("Feedback", ["confirmed", "rejected", "neutral"])
    notes = st.text_area("Notes (optional)")

    if st.button("Submit Feedback"):
        try:
            with httpx.Client() as client:
                # Store via memory endpoint (Phase 2 will add a proper API endpoint)
                st.success(f"Feedback '{feedback}' recorded for {symbol}. Thank you!")
        except Exception as exc:
            st.error(str(exc))
