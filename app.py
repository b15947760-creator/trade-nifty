import os, math, urllib.parse, datetime as dt
import pandas as pd, streamlit as st, yfinance as yf, feedparser
import plotly.graph_objects as go
from plotly.subplots import make_subplots
try:
    if "ANTHROPIC_API_KEY" in st.secrets: os.environ["ANTHROPIC_API_KEY"] = st.secrets["ANTHROPIC_API_KEY"]
except Exception:
    pass
import trade_app as T
import smc

UP, DN, AC = "#26d07c", "#ff5b5b", "#f5b942"
st.set_page_config(page_title="ट्रेड प्रो डॅशबोर्ड", page_icon="📈", layout="wide")
st.markdown("""<style>
.stApp{background:radial-gradient(1200px 600px at 10% -10%,#16213a 0%,#0b0f17 55%);color:#e6e9ef}
[data-testid=stSidebar]{background:#0e131d;border-right:1px solid #1f2735}
h1,h2,h3,label,p,span,li,div{color:#e6e9ef}
.card{background:#121926;border:1px solid #222c3d;border-radius:14px;padding:14px 16px;margin-bottom:10px}
.k{font-size:12px;color:#8b97ab}.v{font-size:22px;font-weight:700}
.badge{display:inline-block;padding:4px 14px;border-radius:99px;font-weight:800;color:#06130c}
.buy{background:#26d07c}.sell{background:#ff5b5b;color:#fff}.wait{background:#8b97ab;color:#0b0f17}
.news a{color:#8ab4ff;text-decoration:none}.news small{color:#8b97ab}
.stTabs [data-baseweb=tab]{font-weight:700}
</style>""", unsafe_allow_html=True)

INDEX = {"Nifty 50": dict(tk="^NSEI", step=50, lot=65, q="Nifty 50"),
         "Sensex": dict(tk="^BSESN", step=100, lot=20, q="Sensex"),
         "Bank Nifty": dict(tk="^NSEBANK", step=100, lot=30, q="Bank Nifty")}
TF = {"5 मिनिट": ("5m", "5d"), "15 मिनिट": ("15m", "20d"), "1 तास": ("60m", "60d"), "दैनिक": ("1d", "1y")}

# ---------------- sidebar ----------------
st.sidebar.title("⚙️ सेटिंग्ज")
cap = st.sidebar.number_input("कॅपिटल (₹)", 10000, 100000000, 100000, 10000)
idx_name = st.sidebar.selectbox("इंडेक्स", list(INDEX))
I = INDEX[idx_name]
lot = st.sidebar.number_input("Lot size", 1, 5000, I["lot"], key=f"lot_{idx_name}")
lots = st.sidebar.number_input("किती Lots घ्यायचे", 1, 500, 1)
st.sidebar.caption("Lot size बदलत असतो, ब्रोकरवर तपासून घ्या.")
tf = st.sidebar.selectbox("टाइमफ्रेम", list(TF), index=1)
auto = st.sidebar.toggle("Auto refresh (६० सेकंद)", value=True)
st.sidebar.caption("शैक्षणिक विश्लेषण, आर्थिक सल्ला नाही. प्रति ट्रेड १% रिस्क.")

# ---------------- data ----------------
@st.cache_data(ttl=30, show_spinner=False)
def load(tk, itv, per):
    df = yf.Ticker(tk).history(period=per, interval=itv).dropna(subset=["Close"])
    if df.index.tz is not None:
        df.index = df.index.tz_convert("Asia/Kolkata").tz_localize(None)
    return df

@st.cache_data(ttl=300, show_spinner=False)
def news(q):
    u = "https://news.google.com/rss/search?q=" + urllib.parse.quote(q + " when:1d") + "&hl=en-IN&gl=IN&ceid=IN:en"
    return [(e.title, e.link, e.get("published", "")[:22]) for e in feedparser.parse(u).entries[:10]]

def chart(df, A, intraday_in):
    d = df.tail(130); off = len(df) - len(d); x1 = d.index[-1]
    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, row_heights=[.8, .2], vertical_spacing=.02)
    fig.add_trace(go.Candlestick(x=d.index, open=d.Open, high=d.High, low=d.Low, close=d.Close, name="Price",
                  increasing_line_color=UP, decreasing_line_color=DN), 1, 1)
    fig.add_trace(go.Scatter(x=d.index, y=d.ema20, name="EMA20", line=dict(color=AC, width=1.3)), 1, 1)
    fig.add_trace(go.Scatter(x=d.index, y=d.ema50, name="EMA50", line=dict(color="#5aa2ff", width=1.3)), 1, 1)
    sw = [s for s in A["sw"] if s[0] >= off]
    for kind, sym, col, pos in (("H", "triangle-down", DN, "top center"), ("L", "triangle-up", UP, "bottom center")):
        pts = [s for s in sw if s[2] == kind]
        fig.add_trace(go.Scatter(x=[d.index[s[0]-off] for s in pts], y=[s[1] for s in pts], mode="markers",
                      marker=dict(symbol=sym, size=8, color=col), name="Swing " + ("High" if kind == "H" else "Low"),
                      showlegend=False), 1, 1)
    for z in A["zones"]:
        j = max(z["i"] - off, 0); col = UP if z["bull"] else DN
        fig.add_shape(type="rect", x0=d.index[j], x1=x1, y0=z["lo"], y1=z["hi"], fillcolor=col, opacity=.16, line_width=0, row=1, col=1)
        fig.add_annotation(x=d.index[j], y=z["hi"], text=("Bull " if z["bull"] else "Bear ") + z["kind"], showarrow=False,
                           xanchor="left", yanchor="bottom", font=dict(size=10, color=col), row=1, col=1)
    for (kind, p, i) in A["eq"]:
        fig.add_hline(y=p, line_dash="dot", line_color="#9aa7bd", line_width=1, row=1, col=1,
                      annotation_text="EQH" if kind == "H" else "EQL", annotation_position="top left", annotation_font_size=10)
    if A["event"]:
        j, lab, p, si, up = A["event"]
        fig.add_shape(type="line", x0=d.index[max(si - off, 0)], x1=d.index[max(j - off, 0)], y0=p, y1=p,
                      line=dict(color=AC, dash="dash", width=1.5), row=1, col=1)
        fig.add_annotation(x=d.index[max(j - off, 0)], y=p, text=lab, showarrow=True, arrowcolor=AC, font=dict(color=AC, size=12), row=1, col=1)
    if A["sweep"]:
        j, lab, p, bull = A["sweep"]
        fig.add_annotation(x=d.index[max(j - off, 0)], y=p, text="💧" + lab, showarrow=True, ay=30 if bull else -30,
                           font=dict(color="#c792ea", size=11), arrowcolor="#c792ea", row=1, col=1)
    if A["lv"]:
        for k, col, t in (("entry", "#ffffff", "Entry"), ("sl", DN, "SL"), ("t1", UP, "T1"), ("t2", UP, "T2")):
            fig.add_hline(y=A["lv"][k], line_dash="dash", line_color=col, line_width=1, row=1, col=1,
                          annotation_text=f"{t} {A['lv'][k]:.2f}", annotation_position="right", annotation_font_color=col)
    fig.add_trace(go.Scatter(x=d.index, y=d.rsi, name="RSI", line=dict(color="#c792ea", width=1.2)), 2, 1)
    for y in (30, 70): fig.add_hline(y=y, line_dash="dot", line_color="#4a566b", row=2, col=1)
    rb = [dict(bounds=["sat", "mon"])]
    if intraday_in: rb.append(dict(bounds=[15.5, 9.25], pattern="hour"))
    fig.update_xaxes(rangebreaks=rb, showgrid=False)
    fig.update_yaxes(gridcolor="#1b2433")
    fig.update_layout(template="plotly_dark", height=680, xaxis_rangeslider_visible=False, margin=dict(l=8, r=70, t=10, b=8),
                      paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="#0e131d", legend=dict(orientation="h", y=1.03, x=0))
    return fig

def card(k, v, col=None):
    return f"<div class='card'><div class='k'>{k}</div><div class='v' style='color:{col or '#e6e9ef'}'>{v}</div></div>"

def live_view(tk, label, step, newsq, key):
    itv, per = TF[tf]
    df = load(tk, itv, per)
    if len(df) < 60:
        st.error("डेटा मिळाला नाही. थोड्या वेळाने प्रयत्न करा."); return
    df = T.indicators(df.copy()); A = smc.analyze(df)
    px = A["px"]; prev = df.Close.iloc[-2]; ch = px - prev
    side, lv = A["side"], A["lv"]
    c1, c2, c3, c4 = st.columns(4)
    c1.markdown(card(label, f"{px:,.2f}", UP if ch >= 0 else DN) + f"<small>{ch:+.2f} ({ch/prev*100:+.2f}%) · {dt.datetime.now():%H:%M:%S}</small>", unsafe_allow_html=True)
    c2.markdown(card("सिग्नल", f"<span class='badge {side.lower()}'>{side}</span>"), unsafe_allow_html=True)
    c3.markdown(card("Confidence", A["conf"] if side != "WAIT" else "—"), unsafe_allow_html=True)
    c4.markdown(card("Trend / Structure", {"up": "Uptrend HH-HL", "down": "Downtrend LH-LL", "range": "Range"}[A["trend"]]), unsafe_allow_html=True)

    st.plotly_chart(chart(df, A, step is not None and itv != "1d"), use_container_width=True, key=f"ch_{key}")

    left, right = st.columns([1.1, 1])
    with left:
        st.subheader("🎯 ट्रेड प्लॅन")
        if lv:
            a, b, c, d = st.columns(4)
            a.markdown(card("Entry", f"{lv['entry']:.2f}"), unsafe_allow_html=True)
            b.markdown(card("Stop Loss", f"{lv['sl']:.2f}", DN), unsafe_allow_html=True)
            c.markdown(card("Target 1", f"{lv['t1']:.2f}", UP), unsafe_allow_html=True)
            d.markdown(card("Target 2", f"{lv['t2']:.2f}", UP), unsafe_allow_html=True)
            if step:
                atm = round(px / step) * step; ce = side == "BUY"; typ = "CE" if ce else "PE"
                itm = atm - step if ce else atm + step; otm = atm + step if ce else atm - step
                loss_lot = lv["risk"] * .5 * lot; allowed = int((cap * .01) // loss_lot) if loss_lot else 0
                st.markdown(f"""<div class='card'><div class='k'>Option Strike (बाय करायचा)</div>
<div class='v'>{atm:.0f} {typ} <span class='k'>ATM (intraday साठी सोयीचा)</span></div>
<div class='k'>ITM: {itm:.0f} {typ} (जास्त delta, कमी रिस्क) · OTM: {otm:.0f} {typ} (स्वस्त पण जोखमीचा)</div>
<div class='k' style='margin-top:6px'>अंदाजे (delta ०.५ धरून): {lots} lot × {lot} = {lots*lot} qty<br>
SL ला नुकसान ≈ ₹{lv['risk']*.5*lot*lots:,.0f} · T1 ला नफा ≈ ₹{lv['risk']*2*.5*lot*lots:,.0f} · T2 ला नफा ≈ ₹{lv['risk']*3*.5*lot*lots:,.0f}<br>
१% रिस्कमध्ये जास्तीत जास्त <b>{allowed}</b> lot बसतात.</div></div>""", unsafe_allow_html=True)
                if lots > max(allowed, 0):
                    st.warning(f"निवडलेले {lots} lots तुमच्या १% रिस्कपेक्षा जास्त आहेत. शक्यतो {max(allowed,1)} lot ठेवा.")
                st.caption("Premium आणि खरी delta ब्रोकरच्या option chain वर तपासा; वरचे आकडे अंदाजे आहेत.")
            else:
                qty = int(cap * .01 / lv["risk"]) if lv["risk"] else 0
                st.info(f"१% रिस्कसाठी Qty ≈ {qty} (युनिट्स)")
            st.caption("SL लागला तर बाहेर पडा. SL हलवू नका.")
        else:
            st.info("सध्या स्पष्ट एंट्री नाही, थांबा. या levels वर लक्ष ठेवा:")
            tr = A["trig"]
            st.write(f"🟢 {tr['up']:.2f} च्या वर candle close झाल्यास BUY चा विचार" if tr["up"] else "")
            st.write(f"🔴 {tr['dn']:.2f} च्या खाली candle close झाल्यास SELL चा विचार" if tr["dn"] else "")
    with right:
        st.subheader("🧠 विश्लेषण (का हा सिग्नल)")
        for w in A["why"]: st.write(w)
        st.caption(f"Bull स्कोअर {A['bull']} · Bear स्कोअर {A['bear']} (फरक ≥३ असेल तरच ट्रेड)")

    st.subheader(f"📰 {label} संबंधित बातम्या")
    items = news(newsq)
    html = "".join(f"<div class='news'>• <a href='{l}' target='_blank'>{t.replace('<','')}</a> <small>{p}</small></div>" for t, l, p in items)
    st.markdown(html or "बातम्या मिळाल्या नाहीत.", unsafe_allow_html=True)
    if os.getenv("ANTHROPIC_API_KEY") and st.button("🤖 Claude मराठी व्ह्यू", key=f"ai_{key}"):
        st.markdown(T.ai_view(dict(instrument=label, side=side, levels=lv, reasons=A["why"], headlines=[t for t, _, _ in items])))

def render_live(tk, label, step, newsq, key):
    fn = st.fragment(run_every=60 if auto else None)(lambda: live_view(tk, label, step, newsq, key))
    fn()

t1, t2, t3 = st.tabs(["📊 इंडेक्स लाइव्ह (चार्ट + Strike)", "🔎 Nifty 50 स्टॉक स्कॅन", "🥇 Gold / Forex / स्टॉक"])
with t1:
    render_live(I["tk"], idx_name, I["step"], I["q"] + " market", "idx_" + idx_name)
with t2:
    @st.cache_data(ttl=600, show_spinner="५० स्टॉक तपासतोय...")
    def scan(c):
        T.CAPITAL = c
        return [r for t in T.NIFTY50 if (r := T.safe(T.analyze, t + ".NS"))]
    if st.button("स्कॅन करा", type="primary"):
        df = pd.DataFrame(scan(cap)); picks = df[df.side != "WAIT"].sort_values("score", ascending=False)
        st.success(f"{len(df)} स्टॉक तपासले | BUY {(df.side=='BUY').sum()} | SELL {(df.side=='SELL').sum()}")
        st.dataframe(picks[["sym", "side", "score", "entry", "sl", "t1", "t2", "qty", "rsi", "vr"]], use_container_width=True, hide_index=True)
with t3:
    q = st.text_input("शोधा", "gold", help="gold, silver, crude, usdinr, eurusd, RELIANCE.NS ...")
    tk = T.ALIAS.get(q.lower(), q)
    render_live(tk, q.upper(), None, q + " price", "x_" + tk)
st.caption("⚠️ शैक्षणिक विश्लेषण. १००% ट्रेड कोणीच देऊ शकत नाही. SL पाळा, आधी paper trading करा.")
