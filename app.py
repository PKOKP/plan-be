import streamlit as st
import streamlit.components.v1 as components
import pandas as pd
import calendar
import html
import json
import os

from openai import OpenAI
from datetime import date, timedelta

from utils.file_loader import load_schedule_csv
from utils.category_mapper import classify_category


# ===================================
# 페이지 설정
# ===================================
st.set_page_config(
    page_title="Plan Be",
    layout="wide"
)

st.title("Plan Be")
st.caption("계획을 실행으로!")


# ===================================
# 카테고리별 색상
# ===================================
category_colors = {
    "학업": "#fdffc1",
    "취미": "#bcceff",
    "알바": "#d0ffc1",
    "기타": "#d5c1ff"
}


# ===================================
# 날짜 이동 헬퍼 및 버튼 콜백 함수
# ===================================
def shift_month(base_date, delta_months):
    month_index = base_date.month - 1 + delta_months
    target_year = base_date.year + month_index // 12
    target_month = month_index % 12 + 1
    max_day = calendar.monthrange(target_year, target_month)[1]
    target_day = min(base_date.day, max_day)

    return date(
        target_year,
        target_month,
        target_day
    )


def go_prev_month():
    st.session_state.selected_date = shift_month(
        st.session_state.selected_date, -1
    )


def go_next_month():
    st.session_state.selected_date = shift_month(
        st.session_state.selected_date, 1
    )


def go_prev_week():
    st.session_state.selected_date = (
        st.session_state.selected_date - timedelta(days=7)
    )


def go_next_week():
    st.session_state.selected_date = (
        st.session_state.selected_date + timedelta(days=7)
    )


# ===================================
# 사이드바
# ===================================
st.sidebar.header("일정 관리")
st.sidebar.subheader("일정 파일 업로드")

uploaded_file = st.sidebar.file_uploader(
    "CSV 파일을 선택하세요.",
    type=["csv"]
)

sample_df = pd.DataFrame({
    "날짜": [
        "2026-12-15",
        "2026-12-17",
        "2026-12-20"
    ],
    "일정": [
        "전공 수업",
        "카페 아르바이트",
        "친구와 영화"
    ],
    "시간": [
        "10:00",
        "18:00",
        "14:00"
    ],
    "장소": [
        "학교",
        "카페",
        "영화관"
    ],
    "카테고리": [
        "학업",
        "알바",
        "취미"
    ]
})

st.sidebar.download_button(
    label="CSV 예시 파일 다운로드",
    data=sample_df.to_csv(
        index=False,
        encoding="utf-8-sig"
    ),
    file_name="plan_be_sample.csv",
    mime="text/csv"
)

st.sidebar.divider()
st.sidebar.header("일정 보기 설정")

view_mode = st.sidebar.radio(
    "보기 방식",
    ["월별", "주별", "일별"]
)

if "selected_date" not in st.session_state:
    st.session_state.selected_date = date.today()

selected_date = st.sidebar.date_input(
    "기준 날짜",
    key="selected_date"
)

selected_category = st.sidebar.selectbox(
    "카테고리 필터",
    ["전체", "학업", "취미", "알바", "기타"]
)


# ===================================
# CSV 파일 불러오기
# ===================================
if uploaded_file is None:
    st.info(
        "왼쪽 사이드바에서 일정 CSV 파일을 업로드해 주세요."
    )
    st.stop()


# 새 파일 업로드 시 완료 체크 및 리포트 초기화
file_signature = f"{uploaded_file.name}_{uploaded_file.size}"

if st.session_state.get("current_file_sig") != file_signature:
    st.session_state.current_file_sig = file_signature
    st.session_state.completed_events = set()
    st.session_state.last_bridge_nonce = ""
    st.session_state.schedule_report = ""


if "completed_events" not in st.session_state:
    st.session_state.completed_events = set()

if "last_bridge_nonce" not in st.session_state:
    st.session_state.last_bridge_nonce = ""

if "schedule_report" not in st.session_state:
    st.session_state.schedule_report = ""


# ===================================
# 캘린더 iframe -> Streamlit 숨김 브릿지
# ===================================
def on_calendar_bridge_change():
    raw_val = st.session_state.get(
        "cal_bridge_input", ""
    ).strip()

    if not raw_val or ":" not in raw_val:
        return

    eid, nonce = raw_val.split(":", 1)

    if nonce == st.session_state.last_bridge_nonce:
        return

    st.session_state.last_bridge_nonce = nonce

    if eid in st.session_state.completed_events:
        st.session_state.completed_events.discard(eid)
    else:
        st.session_state.completed_events.add(eid)


st.text_input(
    "cal_bridge_input",
    key="cal_bridge_input",
    label_visibility="collapsed",
    on_change=on_calendar_bridge_change
)

st.markdown(
    """
    <style>
    div[data-testid="stTextInput"]:has(input[aria-label="cal_bridge_input"]) {
        position: fixed !important;
        left: -9999px !important;
        top: -9999px !important;
        width: 1px !important;
        height: 1px !important;
        opacity: 0 !important;
        pointer-events: none !important;
    }
    </style>
    """,
    unsafe_allow_html=True
)


try:
    df, invalid_rows = load_schedule_csv(uploaded_file)

except Exception as e:
    st.error(
        f"파일을 불러오는 중 오류가 발생했습니다: {e}"
    )
    st.stop()


if df.empty:
    st.error("유효한 일정 데이터가 없습니다.")
    st.stop()


# ===================================
# 카테고리 자동 분류 및 고유 ID 부여
# ===================================
def get_category(row):

    category = str(row["category"]).strip()

    if category in ["학업", "취미", "알바", "기타"]:
        return category

    text = (
        str(row["title"]) +
        " " +
        str(row["place"])
    )

    return classify_category(text)


df["category"] = df.apply(
    get_category,
    axis=1
)

df["date"] = pd.to_datetime(
    df["date"],
    errors="coerce"
).dt.normalize()

df = df.dropna(
    subset=["date"]
).reset_index(drop=True)

df["event_id"] = df.index.astype(str)


def is_event_completed(event_id):
    return str(event_id) in st.session_state.completed_events


def toggle_event_completion(event_id, widget_key):
    eid = str(event_id)

    if st.session_state.get(widget_key, False):
        st.session_state.completed_events.add(eid)
    else:
        st.session_state.completed_events.discard(eid)


# ===================================
# 카테고리 필터
# ===================================
if selected_category == "전체":
    filtered_df = df.copy()
else:
    filtered_df = df[
        df["category"] == selected_category
    ].copy()


# ===================================
# D-Day 계산
# ===================================
def calculate_dday(target_date):

    target_date = pd.Timestamp(
        target_date
    ).normalize()

    today = pd.Timestamp(
        date.today()
    )

    return (target_date - today).days


def format_dday(target_date):

    dday = calculate_dday(target_date)

    if dday == 0:
        return "D-Day"

    elif dday > 0:
        return f"D-{dday}"

    else:
        return f"D+{abs(dday)}"


# ===================================
# HTML 안전 처리
# ===================================
def safe_text(value):

    if pd.isna(value):
        return ""

    return html.escape(str(value))


# ===================================
# GPT 일정 요약 리포트 생성 함수
# ===================================
def generate_schedule_report(schedule_df, completed_ids):

    api_key = None

    try:
        api_key = st.secrets["OPENAI_API_KEY"]
    except (KeyError, FileNotFoundError):
        api_key = os.environ.get("OPENAI_API_KEY")

    if not api_key:
        raise ValueError(
            "OpenAI API 키를 찾을 수 없습니다. "
            ".streamlit/secrets.toml 파일을 확인해 주세요."
        )

    client = OpenAI(api_key=api_key)

    report_data = []

    for _, row in schedule_df.iterrows():

        event_id = str(row["event_id"])

        report_data.append({
            "날짜": pd.Timestamp(
                row["date"]
            ).strftime("%Y-%m-%d"),

            "일정명": str(row["title"]),
            "시간": str(row["time"]),
            "장소": str(row["place"]),
            "카테고리": str(row["category"]),

            "완료 여부": (
                "완료"
                if event_id in completed_ids
                else "미완료"
            )
        })

    schedule_json = json.dumps(
        report_data,
        ensure_ascii=False,
        indent=2
    )

    today_text = date.today().strftime(
        "%Y년 %m월 %d일"
    )

    prompt = f"""
당신은 개인 일정 관리 전문가입니다.

아래는 Plan Be 앱에 등록된 사용자의 일정 데이터입니다.

오늘 날짜: {today_text}

일정 데이터:
{schedule_json}

위 데이터를 바탕으로 한국어 일정 요약 리포트를 작성해 주세요.

다음 항목을 포함해 주세요.

1. 전체 일정 요약
- 등록된 일정의 전체 개수
- 완료된 일정과 미완료 일정의 개수
- 일정의 전반적인 특징

2. 카테고리별 일정 분석
- 학업, 알바, 취미, 기타 일정의 분포
- 어떤 활동에 일정이 집중되어 있는지 분석

3. 날짜별 일정 분석
- 일정이 가장 많은 날짜
- 일정이 몰려 있는 기간
- 일정이 적은 날짜

4. 일정 관리 상태
- 미완료 일정의 특징
- 완료되지 않은 일정 중 우선적으로 확인할 항목

5. 일정 관리 제안
- 시간 배분에 관한 제안
- 일정이 집중된 날짜의 부담을 줄이는 방법
- 실천 가능한 일정 관리 팁

작성 조건:
- 마크다운 소제목은 반드시 `####` 크기 이하만 사용하고, 글머리 기호(-)를 사용해 읽기 쉽게 작성해 주세요.
- 표는 사용하지 마세요.
- 실제 데이터에 없는 내용을 추측하지 마세요.
- 데이터가 부족한 항목은 확인할 수 없다고 표시해 주세요.
- 구체적이고 실용적인 제안을 해 주세요.
- 친절하고 전문적인 어조를 사용해 주세요.
- 일정의 개수와 완료 여부는 제공된 데이터를 기준으로 정확하게 계산해 주세요.
"""

    response = client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[
            {
                "role": "system",
                "content": "당신은 정확하고 실용적인 한국어 개인 일정 관리 분석가입니다."
            },
            {
                "role": "user",
                "content": prompt
            }
        ],
        temperature=0.3
    )

    return response.choices[0].message.content


# ===================================
# 캘린더 일정 블록
# ===================================
def create_event_html(event):

    eid = safe_text(event["event_id"])
    title = safe_text(event["title"])
    event_time = safe_text(event["time"])

    completed = is_event_completed(
        event["event_id"]
    )

    event_color = category_colors.get(
        event["category"],
        "#d5c1ff"
    )

    completed_style = (
        "text-decoration: line-through; opacity: 0.55;"
        if completed else ""
    )

    checked_attr = "checked" if completed else ""

    display_title = (
        f"- {title}"
        if completed
        else title
    )

    return f"""
    <div class="calendar-event"
         style="background-color:{event_color};">

        <label class="cal-event-label" style="{completed_style}">
            <input type="checkbox"
                   class="cal-sync-checkbox"
                   data-eid="{eid}"
                   {checked_attr}>
            <span>
                <strong>{display_title}</strong><br>
                {event_time}
            </span>
        </label>

    </div>
    """


# ===================================
# 플로팅 팝업 HTML
# ===================================
def create_floating_popup(day_events, hidden_count):

    popup_items = ""

    for index, (_, event) in enumerate(
        day_events.iterrows(),
        start=1
    ):

        eid = safe_text(event["event_id"])
        title = safe_text(event["title"])
        event_time = safe_text(event["time"])
        place = safe_text(event["place"])

        completed = is_event_completed(
            event["event_id"]
        )

        event_color = category_colors.get(
            event["category"],
            "#d5c1ff"
        )

        completed_style = (
            "text-decoration: line-through; opacity: 0.55;"
            if completed else ""
        )

        checked_attr = "checked" if completed else ""

        display_title = (
            f"- {title}"
            if completed
            else title
        )

        popup_items += f"""
        <div class="popup-event"
             style="background-color:{event_color};">

            <label class="cal-event-label" style="{completed_style}">
                <input type="checkbox"
                       class="cal-sync-checkbox"
                       data-eid="{eid}"
                       {checked_attr}>
                <div>
                    <strong>{index}. {display_title}</strong>
                    <div>시간: {event_time}</div>
                    <div>장소: {place}</div>
                </div>
            </label>

        </div>
        """

    target_date = day_events.iloc[0]["date"]

    date_label = pd.Timestamp(
        target_date
    ).strftime("%Y년 %m월 %d일")

    return f"""
    <details class="more-details">

        <summary>+{hidden_count}</summary>

        <div class="floating-popup">

            <div class="popup-header">
                <strong>{date_label} 전체 일정</strong>
                <span>총 {len(day_events)}개</span>
            </div>

            <div class="popup-list">
                {popup_items}
            </div>

            <div class="popup-footer">
                +{hidden_count}를 다시 누르면 팝업이 닫힙니다.
            </div>

        </div>

    </details>
    """


# ===================================
# 캘린더 CSS
# ===================================
calendar_css = """
<style>
html, body {
    margin: 0;
    padding: 0;
    background: transparent;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
}

/* 캘린더 전체 외곽 */
.calendar-wrap {
    width: 100%;
    box-sizing: border-box;
    container-type: inline-size;
    position: relative;
    overflow: visible;
    margin-top: 8px;
    margin-bottom: 14px;
    border: 2px solid #b8b8b8;
    border-radius: 22px;
    background-color: white;
    box-shadow: 0 0 0 1px rgba(184,184,184,0.12);
}

/* 캘린더 표 */
.schedule-calendar {
    width: 100%;
    table-layout: fixed;
    border-collapse: separate;
    border-spacing: 0;
    background-color: white;
    border-radius: 20px;
}

/* 요일 */
.schedule-calendar th {
    background-color: #f0f5ff;
    border-right: 1px solid #dddddd;
    border-bottom: 1px solid #dddddd;
    padding: 12px 4px;
    text-align: center;
    font-weight: bold;
    font-size: 14px;
    height: 42px;
    box-sizing: border-box;
}

/* 날짜 칸 */
.schedule-calendar td {
    width: 14.285%;
    height: 125px;
    border-right: 1px solid #dddddd;
    border-bottom: 1px solid #dddddd;
    padding: 7px;
    vertical-align: top;
    background-color: white;
    position: relative;
    overflow: visible;
    overflow-wrap: anywhere;
    box-sizing: border-box;
    transition: transform 0.2s ease, box-shadow 0.2s ease;
}

/* 내부 테두리 */
.schedule-calendar th:last-child,
.schedule-calendar td:last-child {
    border-right: none;
}

.schedule-calendar tbody tr:last-child td {
    border-bottom: none;
}

/* 둥근 모서리 */
.schedule-calendar thead th:first-child {
    border-top-left-radius: 20px;
}

.schedule-calendar thead th:last-child {
    border-top-right-radius: 20px;
}

.schedule-calendar tbody tr:last-child td:first-child {
    border-bottom-left-radius: 20px;
}

.schedule-calendar tbody tr:last-child td:last-child {
    border-bottom-right-radius: 20px;
}

/* 날짜 칸 마우스 오버 */
.schedule-calendar td:hover {
    transform: scale(1.06);
    box-shadow: 0 4px 15px #777777;
    z-index: 5;
}

/* 팝업이 열린 날짜 칸 */
.schedule-calendar td:has(details[open]) {
    z-index: 100;
}

/* 날짜 숫자 */
.calendar-date {
    font-size: 15px;
    font-weight: bold;
    margin-bottom: 7px;
}

/* 오늘 날짜 */
.calendar-date.today {
    font-size: 19.5px;
    color: #d30f1c;
}

/* 캘린더 일정 */
.calendar-event {
    padding: 5px;
    margin-bottom: 5px;
    border-radius: 5px;
    font-size: 12px;
    line-height: 1.4;
    overflow-wrap: anywhere;
}

/* 체크박스 */
.cal-event-label {
    display: flex;
    align-items: flex-start;
    gap: 5px;
    cursor: pointer;
    margin: 0;
}

.cal-sync-checkbox {
    margin-top: 2px;
    width: 13px;
    height: 13px;
    flex-shrink: 0;
    cursor: pointer;
    accent-color: #3b82f6;
}

/* +N 영역 */
.more-details {
    position: relative;
    display: inline-block;
    margin-top: 2px;
}

/* +N 버튼 */
.more-details summary {
    color: #555555;
    font-size: 13px;
    font-weight: bold;
    cursor: pointer;
    list-style: none;
    padding: 4px 6px;
    border-radius: 5px;
    background: #f3f4f6;
    display: inline-block;
}

.more-details summary::-webkit-details-marker {
    display: none;
}

.more-details summary:hover {
    background: #e5e7eb;
}

/* 플로팅 팝업 */
.floating-popup {
    position: absolute;
    top: 24px;
    left: 0;
    width: 28.4cqw;
    max-width: 28.57cqw;
    height: 250px;
    max-height: 250px;
    min-width: 0;
    background: white;
    border: 1px solid #bbbbbb;
    border-radius: 10px;
    box-shadow: 0 5px 20px rgba(0,0,0,0.25);
    z-index: 9999;
    padding: 12px;
    box-sizing: border-box;
    display: flex;
    flex-direction: column;
}

/* 팝업 제목 */
.popup-header {
    flex-shrink: 0;
    padding-bottom: 9px;
    border-bottom: 1px solid #dddddd;
    margin-bottom: 8px;
    display: flex;
    justify-content: space-between;
    gap: 5px;
    font-size: 13px;
}

.popup-header span {
    color: #666666;
    white-space: nowrap;
}

/* 팝업 내부 스크롤 */
.popup-list {
    flex: 1;
    min-height: 0;
    overflow-y: auto;
    overflow-x: hidden;
    padding-right: 5px;
}

/* 팝업 일정 */
.popup-event {
    padding: 9px;
    margin-bottom: 8px;
    border-radius: 7px;
    font-size: 12px;
    line-height: 1.6;
    overflow-wrap: anywhere;
}

/* 팝업 하단 안내 */
.popup-footer {
    flex-shrink: 0;
    padding-top: 7px;
    margin-top: 5px;
    border-top: 1px solid #eeeeee;
    font-size: 10px;
    color: #777777;
}

/* 일별 보기 카드 */
.daily-event-card {
    padding: 11px 12px;
    border-radius: 10px;
    margin-bottom: 12px;
    font-size: 13.5px;
    line-height: 1.55;
    min-height: 105px;
    box-sizing: border-box;
    overflow-wrap: anywhere;
}
</style>
"""


# ===================================
# 캘린더 체크박스 양방향 동기화 스크립트
# ===================================
calendar_sync_script = """
<script>
function updateIframeHeight() {
    if (!window.frameElement) return;

    const calWrap = document.querySelector('.calendar-wrap');
    const dailyCard = document.querySelector('.daily-event-card');
    let maxBottom = 0;

    if (calWrap) {
        const rect = calWrap.getBoundingClientRect();
        maxBottom = Math.max(maxBottom, rect.bottom + 20);
    }

    if (dailyCard) {
        const rect = dailyCard.getBoundingClientRect();
        maxBottom = Math.max(maxBottom, rect.bottom + 14);
    }

    document.querySelectorAll('details[open] .floating-popup').forEach(function(popup) {
        const pRect = popup.getBoundingClientRect();
        maxBottom = Math.max(maxBottom, pRect.bottom + 20);
    });

    if (maxBottom > 0) {
        window.frameElement.style.height =
            Math.ceil(maxBottom) + 'px';
    }
}

window.addEventListener('load', updateIframeHeight);
window.addEventListener('resize', updateIframeHeight);

document.querySelectorAll('details').forEach(function(det) {
    det.addEventListener('toggle', function() {
        setTimeout(updateIframeHeight, 10);
    });
});

if (typeof ResizeObserver !== 'undefined') {
    const ro = new ResizeObserver(updateIframeHeight);
    ro.observe(document.body);
}

setTimeout(updateIframeHeight, 30);

document.addEventListener('change', function(e) {

    const target = e.target;

    if (
        target &&
        target.classList &&
        target.classList.contains('cal-sync-checkbox')
    ) {

        const eid = target.getAttribute('data-eid');
        const parentDoc = window.parent.document;

        const bridgeInput = parentDoc.querySelector(
            'input[aria-label="cal_bridge_input"]'
        );

        if (bridgeInput) {

            const nativeSetter = Object.getOwnPropertyDescriptor(
                window.parent.HTMLInputElement.prototype,
                'value'
            ).set;

            const payload = eid + ':' + Date.now();

            nativeSetter.call(bridgeInput, payload);

            bridgeInput.dispatchEvent(
                new Event('input', { bubbles: true })
            );

            bridgeInput.dispatchEvent(
                new Event('change', { bubbles: true })
            );

            bridgeInput.dispatchEvent(
                new KeyboardEvent('keydown', {
                    key: 'Enter',
                    code: 'Enter',
                    keyCode: 13,
                    which: 13,
                    bubbles: true
                })
            );
        }
    }
});
</script>
"""


# ===================================
# 캘린더 HTML 생성
# ===================================
def create_calendar_html(calendar_days):

    weekdays = [
        "일", "월", "화", "수", "목", "금", "토"
    ]

    html_content = calendar_css
    html_content += '<div class="calendar-wrap">'
    html_content += '<table class="schedule-calendar">'
    html_content += "<thead><tr>"

    for weekday in weekdays:
        html_content += f"<th>{weekday}</th>"

    html_content += "</tr></thead><tbody>"

    today = pd.Timestamp(
        date.today()
    ).normalize()

    for week in calendar_days:

        html_content += "<tr>"

        for day in week:

            if day is None:
                html_content += "<td></td>"
                continue

            current_day = pd.Timestamp(
                day
            ).normalize()

            date_class = (
                "calendar-date today"
                if current_day == today
                else "calendar-date"
            )

            day_events = filtered_df[
                filtered_df["date"] == current_day
            ].copy()

            day_events = day_events.sort_values(
                by="time"
            )

            total_events = len(day_events)

            cell_content = (
                f'<div class="{date_class}">'
                f'{current_day.day}</div>'
            )

            if total_events <= 3:

                for _, event in day_events.iterrows():
                    cell_content += create_event_html(event)

            else:

                visible_events = day_events.head(2)

                for _, event in visible_events.iterrows():
                    cell_content += create_event_html(event)

                hidden_count = total_events - 2

                cell_content += create_floating_popup(
                    day_events,
                    hidden_count
                )

            html_content += f"<td>{cell_content}</td>"

        html_content += "</tr>"

    html_content += "</tbody></table></div>"
    html_content += calendar_sync_script

    return html_content


# ===================================
# 체크박스가 포함된 일정 표 렌더링
# ===================================
def render_schedule_table_with_checkbox(
    target_df,
    table_prefix
):

    col_widths = [
        0.55, 1.35, 2.4, 1.15, 1.0, 1.65, 1.0
    ]

    headers = [
        "완료", "date", "title", "category",
        "time", "place", "D-Day"
    ]

    st.markdown(
        """
        <style>
        .sched-header-box {
            background-color: #f8f9fa;
            color: #555555;
            font-weight: 600;
            font-size: 14px;
            padding: 9px 10px;
            border-top: 1px solid #e5e7eb;
            border-bottom: 1px solid #e5e7eb;
        }

        .sched-cell-text {
            font-size: 14px;
            padding: 6px 10px;
            line-height: 1.5;
            word-break: break-word;
        }

        .sched-row-divider {
            border-bottom: 1px solid #f0f0f0;
            margin: 2px 0 6px 0;
        }
        </style>
        """,
        unsafe_allow_html=True
    )

    header_cols = st.columns(col_widths)

    for col, header_text in zip(
        header_cols,
        headers
    ):

        with col:
            st.markdown(
                f'<div class="sched-header-box">'
                f'{header_text}</div>',
                unsafe_allow_html=True
            )

    for _, row in target_df.iterrows():

        eid = str(row["event_id"])
        completed = is_event_completed(eid)
        cb_key = f"cb_{table_prefix}_{eid}"

        st.session_state[cb_key] = completed

        text_style = (
            "color: #9ca3af; text-decoration: line-through;"
            if completed
            else "color: #222222;"
        )

        row_cols = st.columns(
            col_widths,
            vertical_alignment="center"
        )

        with row_cols[0]:

            st.checkbox(
                "완료 여부",
                key=cb_key,
                label_visibility="collapsed",
                on_change=toggle_event_completion,
                args=(eid, cb_key)
            )

        row_values = [
            row["date"],
            row["title"],
            row["category"],
            row["time"],
            row["place"],
            row["D-Day"]
        ]

        for col, val in zip(
            row_cols[1:],
            row_values
        ):

            with col:

                st.markdown(
                    f'<div class="sched-cell-text" '
                    f'style="{text_style}">'
                    f'{safe_text(val)}</div>',
                    unsafe_allow_html=True
                )

        st.markdown(
            '<div class="sched-row-divider"></div>',
            unsafe_allow_html=True
        )


# ===================================
# 월별 / 주별 달력 데이터 생성
# ===================================
if view_mode == "월별":

    nav_prev, nav_title, nav_next = st.columns(
        [1.2, 7.6, 1.2]
    )

    with nav_prev:

        st.button(
            "◀ 이전 달",
            on_click=go_prev_month,
            use_container_width=True
        )

    with nav_title:

        st.markdown(
            f"<h3 style='text-align:center; margin:0;'>"
            f"{st.session_state.selected_date.year}년 "
            f"{st.session_state.selected_date.month}월</h3>",
            unsafe_allow_html=True
        )

    with nav_next:

        st.button(
            "다음 달 ▶",
            on_click=go_next_month,
            use_container_width=True
        )

    current_date = st.session_state.selected_date

    cal = calendar.Calendar(firstweekday=6)

    month_days = cal.monthdayscalendar(
        current_date.year,
        current_date.month
    )

    calendar_days = []

    for week in month_days:

        converted_week = []

        for day in week:

            if day == 0:
                converted_week.append(None)

            else:
                converted_week.append(
                    pd.Timestamp(
                        current_date.year,
                        current_date.month,
                        day
                    )
                )

        calendar_days.append(converted_week)


elif view_mode == "주별":

    nav_prev, nav_title, nav_next = st.columns(
        [1.2, 7.6, 1.2]
    )

    with nav_prev:

        st.button(
            "◀ 이전 주",
            on_click=go_prev_week,
            use_container_width=True
        )

    with nav_next:

        st.button(
            "다음 주 ▶",
            on_click=go_next_week,
            use_container_width=True
        )

    selected_timestamp = pd.Timestamp(
        st.session_state.selected_date
    )

    week_start = (
        selected_timestamp -
        timedelta(
            days=(selected_timestamp.weekday() + 1) % 7
        )
    )

    week_end = week_start + timedelta(days=6)

    with nav_title:

        st.markdown(
            f"<h3 style='text-align:center; margin:0;'>"
            f"{week_start.strftime('%Y-%m-%d')} ~ "
            f"{week_end.strftime('%Y-%m-%d')}</h3>",
            unsafe_allow_html=True
        )

    calendar_days = [[
        week_start + timedelta(days=i)
        for i in range(7)
    ]]


# ===================================
# 월별 / 주별 캘린더 표시
# ===================================
if view_mode in ["월별", "주별"]:

    calendar_html = create_calendar_html(
        calendar_days
    )

    cal_height = 95 + len(calendar_days) * 165

    components.html(
        calendar_html,
        height=cal_height,
        scrolling=False
    )


# ===================================
# 일별 보기
# ===================================
elif view_mode == "일별":

    current_date = st.session_state.selected_date

    st.subheader(
        f"{current_date.strftime('%Y년 %m월 %d일')} 일정"
    )

    selected_timestamp = pd.Timestamp(
        current_date
    ).normalize()

    daily_df = filtered_df[
        filtered_df["date"] == selected_timestamp
    ].copy()

    daily_df = daily_df.sort_values(
        by="time"
    )

    if daily_df.empty:

        st.info(
            "해당 날짜에 등록된 일정이 없습니다."
        )

    else:

        cards_per_row = 5

        for start in range(
            0,
            len(daily_df),
            cards_per_row
        ):

            row_data = daily_df.iloc[
                start:start + cards_per_row
            ]

            columns = st.columns(cards_per_row)

            for column, (_, row) in zip(
                columns,
                row_data.iterrows()
            ):

                eid = safe_text(row["event_id"])
                category = row["category"]

                completed = is_event_completed(
                    row["event_id"]
                )

                card_color = category_colors.get(
                    category,
                    "#d5c1ff"
                )

                completed_style = (
                    "text-decoration: line-through; opacity: 0.55;"
                    if completed else ""
                )

                checked_attr = (
                    "checked"
                    if completed
                    else ""
                )

                title = safe_text(row["title"])
                event_time = safe_text(row["time"])
                place = safe_text(row["place"])
                category_text = safe_text(category)

                display_title = (
                    f"- {title}"
                    if completed
                    else title
                )

                card_html = (
                    calendar_css
                    + f"""
                    <div class="daily-event-card"
                         style="background-color:{card_color};">

                        <label class="cal-event-label"
                               style="{completed_style}">

                            <input type="checkbox"
                                   class="cal-sync-checkbox"
                                   data-eid="{eid}"
                                   {checked_attr}>

                            <div>
                                <strong>{display_title}</strong><br>
                                시간: {event_time}<br>
                                장소: {place}<br>
                                카테고리: {category_text}
                            </div>

                        </label>
                    </div>
                    """
                    + calendar_sync_script
                )

                with column:

                    components.html(
                        card_html,
                        height=130,
                        scrolling=False
                    )


# ===================================
# 다가오는 일정
# 같은 날짜의 일정을 하나로 묶어서 표시
# ===================================
st.subheader("다가오는 일정")

today = pd.Timestamp(
    date.today()
).normalize()

upcoming_df = filtered_df.copy()

upcoming_df["D-Day"] = (
    upcoming_df["date"] - today
).dt.days

upcoming_df = upcoming_df[
    (upcoming_df["D-Day"] >= 0) &
    (upcoming_df["D-Day"] <= 7)
].copy()

upcoming_df = upcoming_df.sort_values(
    by=["date", "time"]
)


def format_upcoming_titles(group):

    formatted = []

    for _, r in group.iterrows():

        t = safe_text(r["title"])

        if is_event_completed(r["event_id"]):
            formatted.append(f"~~- {t}~~")
        else:
            formatted.append(t)

    return ", ".join(formatted)


if upcoming_df.empty:

    st.info(
        "D-7 이내에 예정된 일정이 없습니다."
    )

else:

    grouped_list = []

    for target_dt, group in upcoming_df.groupby(
        "date",
        sort=True
    ):

        grouped_list.append({
            "date": target_dt,
            "titles": format_upcoming_titles(group)
        })

    for item in grouped_list[:5]:

        dday_text = format_dday(
            item["date"]
        )

        date_text = pd.Timestamp(
            item["date"]
        ).strftime("%Y-%m-%d")

        st.markdown(
            f"**{dday_text}** | "
            f"{item['titles']} "
            f"({date_text})"
        )


# ===================================
# 전체 일정 목록
# ===================================
st.subheader("전체 일정 목록")

if "date_asc" not in st.session_state:
    st.session_state.date_asc = False

if "cat_asc" not in st.session_state:
    st.session_state.cat_asc = True

if "show_all_active" not in st.session_state:
    st.session_state.show_all_active = False

if "past_date_asc" not in st.session_state:
    st.session_state.past_date_asc = False

if "past_cat_asc" not in st.session_state:
    st.session_state.past_cat_asc = True

if "show_all_past" not in st.session_state:
    st.session_state.show_all_past = False


category_order = [
    "학업", "취미", "알바", "기타"
]

base_df = filtered_df.copy()

base_df["category"] = pd.Categorical(
    base_df["category"],
    categories=category_order,
    ordered=True
)

base_df["dday_num"] = base_df["date"].apply(
    calculate_dday
)


# ===================================
# D-Day 및 다가오는 일정
# ===================================
active_df = base_df[
    base_df["dday_num"] >= 0
].copy()

active_df = active_df.sort_values(
    by=["date", "category"],
    ascending=[
        st.session_state.date_asc,
        st.session_state.cat_asc
    ],
    kind="mergesort"
)

active_df["D-Day"] = active_df["date"].apply(
    format_dday
)

active_df["date"] = active_df["date"].dt.strftime(
    "%Y-%m-%d"
)

sort_col1, sort_col2, _ = st.columns(
    [1.3, 1.5, 7.2]
)

date_arrow = (
    "↑"
    if st.session_state.date_asc
    else "↓"
)

cat_arrow = (
    "↑"
    if st.session_state.cat_asc
    else "↓"
)

with sort_col1:

    if st.button(
        f"date {date_arrow}",
        key="active_date_sort",
        use_container_width=True
    ):

        st.session_state.date_asc = (
            not st.session_state.date_asc
        )

        st.rerun()


with sort_col2:

    if st.button(
        f"category {cat_arrow}",
        key="active_cat_sort",
        use_container_width=True
    ):

        st.session_state.cat_asc = (
            not st.session_state.cat_asc
        )

        st.rerun()


total_active = len(active_df)

if total_active == 0:

    st.info("예정된 일정이 없습니다.")

else:

    if (
        st.session_state.show_all_active
        or total_active <= 5
    ):

        visible_active_df = active_df

    else:

        visible_active_df = active_df.head(5)

    render_schedule_table_with_checkbox(
        visible_active_df,
        "active"
    )

    if total_active > 5:

        hidden_active_count = total_active - 5

        active_btn_col, _ = st.columns(
            [1.5, 8.5]
        )

        with active_btn_col:

            if not st.session_state.show_all_active:

                if st.button(
                    f"+{hidden_active_count}",
                    key="expand_active_btn",
                    use_container_width=True
                ):

                    st.session_state.show_all_active = True
                    st.rerun()

            else:

                if st.button(
                    "접기",
                    key="collapse_active_btn",
                    use_container_width=True
                ):

                    st.session_state.show_all_active = False
                    st.rerun()


# ===================================
# 지난 일정 목록
# ===================================
st.subheader("지난 일정")

past_df = base_df[
    base_df["dday_num"] < 0
].copy()

past_df = past_df.sort_values(
    by=["date", "category"],
    ascending=[
        st.session_state.past_date_asc,
        st.session_state.past_cat_asc
    ],
    kind="mergesort"
)

past_df["D-Day"] = past_df["date"].apply(
    format_dday
)

past_df["date"] = past_df["date"].dt.strftime(
    "%Y-%m-%d"
)

past_sort_col1, past_sort_col2, _ = st.columns(
    [1.3, 1.5, 7.2]
)

past_date_arrow = (
    "↑"
    if st.session_state.past_date_asc
    else "↓"
)

past_cat_arrow = (
    "↑"
    if st.session_state.past_cat_asc
    else "↓"
)

with past_sort_col1:

    if st.button(
        f"date {past_date_arrow}",
        key="past_date_sort",
        use_container_width=True
    ):

        st.session_state.past_date_asc = (
            not st.session_state.past_date_asc
        )

        st.rerun()


with past_sort_col2:

    if st.button(
        f"category {past_cat_arrow}",
        key="past_cat_sort",
        use_container_width=True
    ):

        st.session_state.past_cat_asc = (
            not st.session_state.past_cat_asc
        )

        st.rerun()


total_past = len(past_df)

if total_past == 0:

    st.info("지난 일정이 없습니다.")

else:

    if (
        st.session_state.show_all_past
        or total_past <= 5
    ):

        visible_past_df = past_df

    else:

        visible_past_df = past_df.head(5)

    render_schedule_table_with_checkbox(
        visible_past_df,
        "past"
    )

    if total_past > 5:

        hidden_past_count = total_past - 5

        btn_col, _ = st.columns(
            [1.5, 8.5]
        )

        with btn_col:

            if not st.session_state.show_all_past:

                if st.button(
                    f"+{hidden_past_count}",
                    key="expand_past_btn",
                    use_container_width=True
                ):

                    st.session_state.show_all_past = True
                    st.rerun()

            else:

                if st.button(
                    "접기",
                    key="collapse_past_btn",
                    use_container_width=True
                ):

                    st.session_state.show_all_past = False
                    st.rerun()


# ===================================
# AI 일정 요약 리포트 화면
# ===================================
st.divider()

st.subheader("AI 일정 요약 리포트")

st.write(
    "GPT가 등록된 일정을 분석하여 "
    "일정 현황과 시간 관리 제안을 작성합니다."
)

st.caption(
    "현재 선택된 카테고리 필터가 적용된 일정 데이터가 "
    "OpenAI API로 전송됩니다."
)

report_col1, report_col2 = st.columns([2, 8])

with report_col1:

    create_report_clicked = st.button(
        "요약 리포트 작성",
        type="primary",
        use_container_width=True
    )

if create_report_clicked:

    if filtered_df.empty:

        st.warning(
            "분석할 일정이 없습니다."
        )

    else:

        with st.spinner(
            "GPT가 일정을 분석하고 리포트를 작성하고 있습니다..."
        ):

            try:

                report = generate_schedule_report(
                    filtered_df,
                    st.session_state.completed_events
                )

                st.session_state.schedule_report = report

                st.success(
                    "요약 리포트 작성이 완료되었습니다!"
                )

            except Exception as e:

                st.error(
                    f"리포트 생성 중 오류가 발생했습니다: {e}"
                )


# 작성된 리포트 표시
if st.session_state.schedule_report:

    st.markdown("### 작성된 일정 요약 리포트")

    st.markdown(
        st.session_state.schedule_report
    )

    download_col, close_col = st.columns([2, 8])

    with download_col:

        st.download_button(
            label="TXT 다운로드",
            data=st.session_state.schedule_report,
            file_name="Plan_Be_일정_요약_리포트.txt",
            mime="text/plain",
            use_container_width=True
        )

    with close_col:

        if st.button(
            "리포트 닫기",
            use_container_width=True
        ):
            st.session_state.schedule_report = ""
            st.rerun()


st.divider()


# ===================================
# CSV 다운로드
# ===================================
download_df = filtered_df.copy()

download_df["완료"] = download_df["event_id"].apply(
    lambda eid: (
        "O"
        if is_event_completed(eid)
        else "X"
    )
)

download_df = download_df.drop(
    columns=["event_id"]
)

download_df["date"] = download_df["date"].dt.strftime(
    "%Y-%m-%d"
)

st.download_button(
    label="전체 일정 CSV 다운로드",
    data=download_df.to_csv(
        index=False,
        encoding="utf-8-sig"
    ),
    file_name="plan_be_schedule.csv",
    mime="text/csv"
)