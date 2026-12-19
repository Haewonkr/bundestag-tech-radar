"""연방의회 기술 담론 레이더 — data/radar.db를 읽기만 하는 대시보드.  streamlit run app.py"""
import json
import re
import sqlite3

from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

DB = Path(__file__).resolve().parent / "data" / "radar.db"
# 아래 셋은 radar.db를 만든 파이프라인(매칭 단어·분류 코드북)과 같아야 한다.
PROPOSED = {
    "KI": ["KI", "Künstliche Intelligenz", "maschinelles Lernen", "Sprachmodell", "Chatbot", "ChatGPT", "AI Act"],
    "Halbleiter": ["Halbleiter", "Chip", "Mikroelektronik", "Intel"],
    "Quanten": ["Quantencomputer", "Quantencomputing", "Quantentechnologie", "Quantenkommunikation", "Quantensensorik"],
}
FRAMES = ["경제·경쟁력", "안보·기술주권", "윤리·기본권", "규제·거버넌스", "연구·교육", "노동·사회", "기타"]
STANCES = ["긍정", "우려", "중립"]

st.set_page_config("연방의회 기술 담론 레이더", layout="wide")

TECH = {"KI": "AI", "Halbleiter": "반도체", "Quanten": "양자"}  # DB 키 → 화면 이름
TECH_HELP = "찾는 독일어 단어  \n" + "  \n".join(f"**{TECH[k]}**: {', '.join(v)}" for k, v in PROPOSED.items())
# 정당 → 약식 성향 표기. 순서 = 화면 정렬(좌 → 우, 무소속 마지막). 목록에 없는 값은 그대로 보이고 맨 뒤로 간다.
PARTY = {
    "Die Linke": "Die Linke · 좌파",
    "BSW": "BSW · 좌파 포퓰리즘",
    "BÜNDNIS 90/DIE GRÜNEN": "Grüne · 녹색·중도좌파",
    "SPD": "SPD · 중도좌파",
    "SPDSPD": "SPD · 중도좌파",  # DB에 섞인 표기 오류(4건)
    "FDP": "FDP · 자유주의(친시장)",
    "CDU/CSU": "CDU/CSU · 중도우파",
    "AfD": "AfD · 극우",
    "fraktionslos": "무소속",
}
PARTY_ORDER = list(dict.fromkeys(PARTY.values()))
KIND = {"Rede": "연설", "Befragung": "정부 질의", "Kurzintervention": "짧은 개입", "Erwiderung": "반론",
        "Geschäftsordnung": "의사진행 발언", "Bundesrat": "연방참사원 발언"}
EVENTS = [("2021-10-26", "20대 의회기 시작"), ("2022-11-30", "ChatGPT 공개"),
          ("2024-08-01", "EU AI법 발효"), ("2025-03-25", "21대 의회기 시작")]


@st.cache_data
def load():
    con = sqlite3.connect(DB)
    sp = pd.read_sql("SELECT date FROM speeches", con)
    m = pd.read_sql("""SELECT m.id, m.keyword, m.snippet, s.date, s.period, s.speaker, COALESCE(s.party, '기타') AS party, s.kind,
                              l.relevant, l.stance, l.frames_json, l.summary_ko, l.quote, l.quote_ok
                       FROM matches m JOIN speeches s ON s.id = m.speech_id LEFT JOIN labels l ON l.id = m.id""", con)
    m["party"] = m.party.map(lambda p: PARTY.get(p, p))
    return sp, m


def quarter(dates):
    return pd.to_datetime(dates).dt.to_period("Q").astype(str)


def by_party(labels):
    """정당 표기를 좌 → 우 순서로."""
    return sorted(labels, key=lambda p: PARTY_ORDER.index(p) if p in PARTY_ORDER else len(PARTY_ORDER))


def heat(counts, lab):
    """정당 × 항목 개수 → 행 비율 표(진할수록 그 정당 안에서 비중이 큼) + 발언 수 열."""
    share = counts.div(counts.sum(axis=1), axis=0)
    share.insert(0, "발언 수", lab.groupby("party").size())
    share = share.reindex(by_party(share.index)).rename_axis("정당")
    cols = list(counts.columns)
    return share.style.format("{:.0%}", subset=cols).background_gradient(cmap="Blues", subset=cols, vmin=0, vmax=1)


def pick_tech(key, other):
    """②·③ 위 기술 선택. 한 탭에서 바꾸면 다른 탭도 같이 바뀐다."""
    st.session_state.setdefault(key, "KI")
    return st.segmented_control("기술", list(TECH), required=True, format_func=TECH.get, key=key,
                                help=TECH_HELP, on_change=lambda: st.session_state.update({other: st.session_state[key]}))


def trend_chart(m, sp):
    total = sp.groupby(quarter(sp.date)).size()
    hits = m.groupby([quarter(m.date), "keyword"]).size().unstack(fill_value=0).reindex(total.index, columns=list(TECH), fill_value=0)
    d = (hits.div(total, axis=0) * 1000).rename(columns=TECH).rename_axis("분기").reset_index().melt("분기", var_name="기술", value_name="값")
    d["날짜"] = pd.PeriodIndex(d["분기"], freq="Q").to_timestamp()
    d["분기"] = d["분기"].str.replace("Q", "년 ") + "분기"
    x = alt.X("날짜:T", title=None, axis=alt.Axis(format="%Y", tickCount="year", labelAngle=0))
    lines = alt.Chart(d).mark_line(point=True).encode(
        x, alt.Y("값:Q", title="발언 1,000개당 언급 발언 수"),
        alt.Color("기술:N", sort=list(TECH.values()), scale=alt.Scale(domain=list(TECH.values()), range=["#1f6fd1", "#e8731a", "#2a9d4b"]), legend=alt.Legend(title=None, orient="top")),
        tooltip=["분기", "기술", alt.Tooltip("값:Q", format=".1f", title="1,000개당")])
    ev = pd.DataFrame(EVENTS, columns=["날짜", "사건"]).assign(날짜=lambda e: pd.to_datetime(e["날짜"]))
    rules = alt.Chart(ev).mark_rule(color="gray", strokeDash=[4, 4]).encode(x, tooltip=["사건"])
    text = alt.Chart(ev).mark_text(align="left", dx=4, dy=-6, angle=0, color="gray", baseline="bottom").encode(x, y=alt.value(12), text="사건")
    return (rules + text + lines).properties(height=420)


sp, m = load()
st.title("연방의회 기술 담론 레이더")
st.caption(f"독일 연방의회 본회의 발언 {len(sp):,}개 ({sp.date.min()} ~ {sp.date.max()}) 가운데 AI·반도체·양자 기술을 언급한 발언")

passing = st.toggle("지나가는 언급도 포함", False)
st.caption("꺼 두면 그 기술을 실제로 논의한 발언만 셉니다. 켜면 이름만 스치듯 나온 발언까지 셉니다.")
classified = m[m.stance.notna()]
mm, lab_all = (m, classified) if passing else (m[m.relevant == 1], classified[classified.relevant == 1])

t1, t2, t3 = st.tabs(["① 시기별 추이", "② 정당별 관점", "③ 발언 탐색"])

with t1:
    st.subheader("세 기술 비교: 본회의 발언 1,000개당 언급 발언 수 (분기별)")
    st.altair_chart(trend_chart(mm, sp), width="stretch")

with t2:
    kw = pick_tech("tech2", "tech3")
    lab = lab_all[lab_all.keyword == kw]
    if lab.empty:
        st.info("이 조건에 맞는 발언이 없습니다.")
    else:
        f = lab.assign(frame=lab.frames_json.map(json.loads)).explode("frame")
        st.subheader(f"{TECH[kw]}: 정당별 프레임 비중")
        st.dataframe(heat(pd.crosstab(f.party, f.frame).reindex(columns=list(FRAMES), fill_value=0), lab))
        st.caption("한 발언에 프레임이 최대 2개라서, 비중은 정당 안의 프레임 언급 수를 기준으로 합니다.")
        st.subheader(f"{TECH[kw]}: 정당별 입장")
        st.dataframe(heat(pd.crosstab(lab.party, lab.stance).reindex(columns=STANCES, fill_value=0), lab))
        st.caption("발언 수가 적은 정당은 비율이 크게 흔들립니다. 발언 수 열을 함께 보세요. 정당 성향은 약식 표기이며, 정당은 왼쪽 → 오른쪽 순서입니다.")

with t3:
    kw = pick_tech("tech3", "tech2")
    lab = lab_all[lab_all.keyword == kw]
    c1, c2, c3, c4 = st.columns(4)
    parties = c1.multiselect("정당", by_party(lab.party.unique()), placeholder="전체")
    stances = c2.multiselect("입장", STANCES, placeholder="전체")
    frame = c3.selectbox("프레임", ["전체", *FRAMES])
    q = c4.text_input("검색 (독일어 원문·한국어 요약)")
    view = lab
    if parties:
        view = view[view.party.isin(parties)]
    if stances:
        view = view[view.stance.isin(stances)]
    if frame != "전체":
        view = view[view.frames_json.map(lambda s: frame in json.loads(s))]
    if q:
        view = view[view.snippet.str.contains(q, case=False, regex=False) | view.summary_ko.str.contains(q, case=False, regex=False)]
    view = view.sort_values("date", ascending=False)
    st.caption(f"{len(view)}건" + (" · 최근 50건만 표시" if len(view) > 50 else ""))
    for r in view.head(50).itertuples():
        with st.expander(f"{r.date} · {r.speaker} ({r.party}) · {r.stance} · {', '.join(json.loads(r.frames_json))}"):
            st.markdown(f"**요약** {r.summary_ko}")
            st.markdown(f"**인용** „{r.quote}“" + ("" if r.quote_ok else "  \n:orange[⚠ 원문과 글자가 다름]"))
            st.markdown("**원문** (키워드가 나온 문단과 앞뒤 문단)")
            st.markdown(re.sub(r"([*_#\[\]`<>|])", r"\\\1", r.snippet))  # 원문 속 기호가 서식으로 바뀌지 않게
            st.caption(f"{r.period}대 의회기 · {KIND.get(r.kind, r.kind)}")

with st.expander("분석 방법"):
    st.markdown("""
1. **단어 찾기** — 본회의 발언 전체에서 기술별 독일어 단어(예: KI, Halbleiter, Quantencomputer)가 나온 발언을 찾습니다.
2. **뜻 거르기** — 반도체는 'Chip'처럼 다른 뜻으로도 쓰이는 단어가 있어서, 문맥상 반도체 이야기인 경우만 남깁니다.
3. **언어모델 판정** — 남은 발언마다 언어모델(LLM)이 ① 기술을 실제로 논의했는지, ② 입장(긍정·우려·중립), ③ 어떤 관점(경제, 안보, 윤리 등)에서 말했는지 판정합니다.

**주의** — 선거나 휴회로 회의가 적은 분기는 발언 수가 작아서 값이 크게 출렁일 수 있습니다.
""")
