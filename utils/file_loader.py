
import pandas as pd


COLUMN_ALIASES = {
    "날짜": "date",
    "일자": "date",
    "date": "date",
    "일정": "title",
    "일정명": "title",
    "제목": "title",
    "내용": "title",
    "title": "title",
    "시간": "time",
    "time": "time",
    "장소": "place",
    "위치": "place",
    "place": "place",
    "카테고리": "category",
    "분류": "category",
    "category": "category"
}


def load_schedule_csv(file):

    try:
        df = pd.read_csv(
            file,
            encoding="utf-8-sig"
        )

    except UnicodeDecodeError:
        file.seek(0)

        df = pd.read_csv(
            file,
            encoding="cp949"
        )

    # 열 이름 정리
    df.columns = [
        str(column).strip().lower()
        for column in df.columns
    ]

    # 열 이름 통일
    rename_columns = {
        column: COLUMN_ALIASES[column]
        for column in df.columns
        if column in COLUMN_ALIASES
    }

    df = df.rename(columns=rename_columns)

    # 필수 열 확인
    if "date" not in df.columns:
        raise ValueError("날짜 열이 필요합니다.")

    if "title" not in df.columns:
        raise ValueError("일정명 열이 필요합니다.")

    # 선택 열이 없으면 빈 열 생성
    for column in ["time", "place", "category"]:
        if column not in df.columns:
            df[column] = ""

    # 문자열 데이터 정리
    for column in ["title", "time", "place", "category"]:
        df[column] = (
            df[column]
            .fillna("")
            .astype(str)
            .str.strip()
        )

    # 날짜 전처리
    # 시각 정보를 제거하고 날짜만 유지
    df["date"] = pd.to_datetime(
        df["date"],
        errors="coerce"
    ).dt.normalize()

    # 유효하지 않은 데이터 분리
    invalid_mask = (
        df["date"].isna()
        | (df["title"] == "")
    )

    invalid_rows = df.loc[invalid_mask].copy()

    valid_df = df.loc[~invalid_mask].copy()

    # 필요한 열만 남기기
    valid_df = valid_df[
        ["date", "title", "time", "place", "category"]
    ]

    return valid_df, invalid_rows
