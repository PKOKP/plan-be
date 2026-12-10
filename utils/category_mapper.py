
KEYWORDS = {
    "학업": [
        "과제", "시험", "공부", "수업", "강의",
        "학교", "도서관", "발표", "레포트",
        "조별", "팀플", "실습", "퀴즈", "전공"
    ],

    "알바": [
        "알바", "아르바이트", "근무", "출근",
        "퇴근", "매장", "카페 근무", "서빙",
        "마감", "오픈", "시급"
    ],

    "취미": [
        "운동", "헬스", "영화", "독서", "게임",
        "여행", "친구", "산책", "취미", "요리",
        "쇼핑", "공연", "전시", "모임"
    ]
}


def classify_category(text):

    normalized_text = (
        str(text)
        .lower()
        .replace(" ", "")
    )

    scores = {}

    for category, keywords in KEYWORDS.items():

        score = 0

        for keyword in keywords:

            normalized_keyword = (
                keyword.lower().replace(" ", "")
            )

            if normalized_keyword in normalized_text:
                score += 1

        scores[category] = score

    best_category = max(
        scores,
        key=scores.get
    )

    if scores[best_category] == 0:
        return "기타"

    return best_category
