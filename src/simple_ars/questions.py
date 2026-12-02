"""Question file: YAML load and validation (design-plan §5)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import yaml

LANGUAGES = ("en", "zh-TW", "bilingual")
TYPES = ("choice", "text")
ID_RE = re.compile(r"^[a-z0-9-]{1,40}$")
CODE_RE = re.compile(r"^[0-9]{4}$")

TOP_KEYS = {"title", "subtitle", "code", "language", "questions"}
QUESTION_KEYS = {"id", "code", "type", "title", "subtitle", "options", "hide_results", "cloud_language"}


class _Loader(yaml.SafeLoader):
    """SafeLoader where only true/false are booleans, so options like [Yes, No] stay text (YAML 1.1 quirk)."""


_Loader.yaml_implicit_resolvers = {
    k: [(tag, rx) for tag, rx in v if tag != "tag:yaml.org,2002:bool"]
    for k, v in yaml.SafeLoader.yaml_implicit_resolvers.items()
}
for _ch in "tTfF":
    _Loader.yaml_implicit_resolvers[_ch].append(
        ("tag:yaml.org,2002:bool", re.compile(r"^(?:true|True|TRUE|false|False|FALSE)$"))
    )


@dataclass(frozen=True)
class Question:
    id: str
    type: str
    title: str
    subtitle: str = ""
    options: tuple[str, ...] = ()
    code: str | None = None
    hide_results: bool = False
    cloud_language: str = "bilingual"


@dataclass(frozen=True)
class QuestionFile:
    title: str
    language: str
    questions: tuple[Question, ...]
    subtitle: str = ""        # shown on the title page
    code: str | None = None   # session code: typed on the landing page to join before any question opens

    def index_of(self, question_id: str) -> int | None:
        for i, q in enumerate(self.questions):
            if q.id == question_id:
                return i
        return None


class QuestionFileError(Exception):
    def __init__(self, errors: list[str]):
        self.errors = errors
        super().__init__("\n".join(errors))


def load_questions(path: str | Path) -> tuple[QuestionFile, list[str]]:
    """Read and validate a question file. Returns (file, warnings); raises QuestionFileError."""
    try:
        text = Path(path).read_text(encoding="utf-8")
    except OSError as e:
        raise QuestionFileError([f"cannot read {path}: {e.strerror or e}"]) from e
    except UnicodeDecodeError as e:
        raise QuestionFileError([f"{path} is not UTF-8: {e}"]) from e
    return parse_questions(text)


def parse_questions(text: str) -> tuple[QuestionFile, list[str]]:
    try:
        data = yaml.load(text, Loader=_Loader)  # noqa: S506 - SafeLoader subclass
    except yaml.YAMLError as e:
        mark = getattr(e, "problem_mark", None)
        where = f" (line {mark.line + 1}, column {mark.column + 1})" if mark else ""
        problem = getattr(e, "problem", None) or str(e)
        raise QuestionFileError([f"YAML syntax error{where}: {problem}"]) from e

    errors: list[str] = []
    warnings: list[str] = []

    if not isinstance(data, dict):
        raise QuestionFileError(["the file must be a mapping with a 'questions' list"])

    for key in data:
        if key not in TOP_KEYS:
            warnings.append(f"unknown top-level key '{key}' ignored")

    title = data.get("title")
    if not isinstance(title, str) or not 1 <= len(title.strip()) <= 200:
        errors.append("title: is required (the title page shows it), 1–200 characters")
        title = ""

    file_subtitle = data.get("subtitle", "") or ""
    if not isinstance(file_subtitle, str) or len(file_subtitle) > 200:
        errors.append("subtitle: must be a string of at most 200 characters")
        file_subtitle = ""

    session_code = data.get("code")
    if session_code is not None:
        if not isinstance(session_code, str):
            errors.append('code: must be a quoted 4-digit string — quote the code, e.g. code: "0123"')
            session_code = None
        elif not CODE_RE.match(session_code):
            errors.append(f"code: must be exactly 4 digits (got {session_code!r})")
            session_code = None

    language = data.get("language", "bilingual")
    if language not in LANGUAGES:
        errors.append(f"language: must be one of {', '.join(LANGUAGES)} (got {language!r})")
        language = "bilingual"

    raw_questions = data.get("questions")
    if not isinstance(raw_questions, list) or not raw_questions:
        errors.append("questions: must be a list with 1 to 200 items")
        raise QuestionFileError(errors)
    if len(raw_questions) > 200:
        errors.append(f"questions: at most 200 items (got {len(raw_questions)})")

    questions: list[Question] = []
    seen_ids: set[str] = set()
    seen_codes: dict[str, str] = {session_code: "the title page"} if session_code else {}

    for i, raw in enumerate(raw_questions):
        label = f"question #{i + 1}"
        if not isinstance(raw, dict):
            errors.append(f"{label}: must be a mapping")
            continue
        qid = raw.get("id")
        if isinstance(qid, str) and ID_RE.match(qid):
            label = f"question '{qid}'"
            if qid in seen_ids:
                errors.append(f"{label}: duplicate id")
            seen_ids.add(qid)
        else:
            errors.append(f"{label}: id must match [a-z0-9-]{{1,40}} (got {qid!r})")

        for key in raw:
            if key not in QUESTION_KEYS:
                warnings.append(f"{label}: unknown key '{key}' ignored")

        qtype = raw.get("type")
        if qtype not in TYPES:
            errors.append(f"{label}: type must be 'choice' or 'text' (got {qtype!r})")

        qtitle = raw.get("title")
        if not isinstance(qtitle, str) or not 1 <= len(qtitle.strip()) <= 200:
            errors.append(f"{label}: title is required, 1–200 characters")
            qtitle = ""

        subtitle = raw.get("subtitle", "") or ""
        if not isinstance(subtitle, str) or len(subtitle) > 200:
            errors.append(f"{label}: subtitle must be a string of at most 200 characters")
            subtitle = ""

        code = raw.get("code")
        if code is not None:
            if not isinstance(code, str):
                errors.append(f"{label}: code must be a quoted 4-digit string — quote the code, e.g. code: \"0123\"")
                code = None
            elif not CODE_RE.match(code):
                errors.append(f"{label}: code must be exactly 4 digits (got {code!r})")
                code = None
            elif code in seen_codes:
                errors.append(f"{label}: code {code} is already used by '{seen_codes[code]}'")
            else:
                seen_codes[code] = qid if isinstance(qid, str) else label

        options = raw.get("options")
        opts: tuple[str, ...] = ()
        if qtype == "choice":
            if not isinstance(options, list) or not 2 <= len(options) <= 8:
                errors.append(f"{label}: choice questions need 2–8 options")
            else:
                for j, opt in enumerate(options):
                    if not isinstance(opt, (str, int, float)) or isinstance(opt, bool):
                        errors.append(f"{label}: option {j + 1} must be text")
                        continue
                    opt = str(opt).strip()
                    if not 1 <= len(opt) <= 80:
                        errors.append(f"{label}: option {j + 1} must be 1–80 characters")
                opts = tuple(str(o).strip() for o in options if isinstance(o, (str, int, float)))
        elif qtype == "text" and options is not None:
            errors.append(f"{label}: text questions must not have options")

        hide = raw.get("hide_results", False)
        if not isinstance(hide, bool):
            errors.append(f"{label}: hide_results must be true or false")
            hide = False

        cloud_language = raw.get("cloud_language", language)
        if cloud_language not in LANGUAGES:
            errors.append(f"{label}: cloud_language must be one of {', '.join(LANGUAGES)}")
            cloud_language = language
        if qtype == "choice" and "cloud_language" in raw:
            warnings.append(f"{label}: cloud_language only applies to text questions")

        questions.append(
            Question(
                id=qid if isinstance(qid, str) else "",
                type=qtype if qtype in TYPES else "choice",
                title=qtitle.strip(),
                subtitle=subtitle.strip(),
                options=opts,
                code=code,
                hide_results=hide,
                cloud_language=cloud_language,
            )
        )

    if errors:
        raise QuestionFileError(errors)
    qf = QuestionFile(
        title=title.strip(), language=language, questions=tuple(questions),
        subtitle=file_subtitle.strip(), code=session_code,
    )
    return qf, warnings
