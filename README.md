# 연방의회 기술 담론 레이더

독일 연방의회 본회의 발언(19~21대 의회기)에서 AI·반도체·양자 기술을 언급한 발언을 모아 보여 주는 Streamlit 웹앱입니다.

- **① 시기별 추이**: 분기별로 본회의 발언 1,000개당 각 기술을 언급한 발언 수
- **② 정당별 관점**: 정당마다 어떤 프레임(경제, 안보, 윤리 등)과 입장(긍정·우려·중립)으로 말했는지
- **③ 발언 탐색**: 정당·입장·프레임·검색어로 발언을 골라 한국어 요약과 독일어 원문 보기

데이터는 `data/radar.db`(SQLite)에 들어 있고 앱은 이 파일을 읽기만 합니다. 입장·프레임·요약은 언어모델(LLM)이 분류한 결과입니다.

## 설치와 실행

Python 3.11 이상이 필요합니다.

```bash
git clone https://github.com/Haewonkr/bundestag-tech-radar.git
cd bundestag-tech-radar
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/streamlit run app.py
```

브라우저에서 http://localhost:8501 이 열립니다.
