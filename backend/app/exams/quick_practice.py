"""Server-owned selection and immutable display order for an attempt."""
import random
import re


MINUTES = (10, 15, 20, 30)
INLINE_OPTION_MARKER_RE = re.compile(r"\[[A-D]:")


def can_shuffle_question_options(question):
    if not question.get("practice", {}).get("shuffle_options", True):
        return False
    stem = question.get("stem") or ""
    if len(INLINE_OPTION_MARKER_RE.findall(stem)) >= 2:
        return False
    return True


def groups(content):
    # Merge overlapping passage and explicitly reviewed dependency groups.
    items = content["questions"]
    parents = list(range(len(items)))

    def root(index):
        while parents[index] != index:
            parents[index] = parents[parents[index]]
            index = parents[index]
        return index

    owners = {}
    for index, question in enumerate(items):
        keys = [("passage", question.get("passage_id")),
                ("group", question.get("practice", {}).get("group_id"))]
        for kind, key in keys:
            if key is not None:
                if (kind, key) in owners:
                    parents[root(index)] = root(owners[kind, key])
                else:
                    owners[kind, key] = index
    grouped = {}
    for index, question in enumerate(items):
        grouped.setdefault(root(index), []).append(question)
    return list(grouped.values())


def choose_groups(units, target, rng=None):
    ordered = list(units)
    if rng is not None:
        rng.shuffle(ordered)
    reachable = {0: ()}
    for index, unit in enumerate(ordered):
        for count, selected in list(reachable.items()):
            total = count + len(unit)
            if total <= target and total not in reachable:
                reachable[total] = (*selected, index)
    best = max(reachable)
    return [ordered[index] for index in reachable[best]]


def capabilities(content):
    approved = content["exam"].get("practice", {})
    return {"shuffleQuestionsAvailable": approved.get("shuffle_questions") is not False,
            "shuffleOptionsAvailable": approved.get("shuffle_options") is not False and any(
                can_shuffle_question_options(q) for q in content["questions"])}


def practice_options(content):
    count = len(content["questions"])
    duration = content["exam"]["duration_seconds"]
    units = groups(content)
    options = []
    for minutes in MINUTES:
        if minutes * 60 >= duration:
            continue
        target = max(1, count * minutes * 60 // duration)
        selected = sum(len(unit) for unit in choose_groups(units, target))
        item = {"durationMinutes": minutes, "targetQuestionCount": target,
                "questionCount": selected, "available": selected > 0}
        if not selected:
            item["reason"] = "Nhóm câu nhỏ nhất cần thời lượng dài hơn."
        options.append(item)
    return options


def configure(content, mode="full", duration_minutes=None, shuffle_questions=None, shuffle_options=None, rng=None):
    """Validation is shared by API and tests; persisted IDs contain no answer key."""
    rng = rng or random.SystemRandom()
    available = capabilities(content)
    if mode == "full" and duration_minutes is not None:
        raise ValueError("Nguyên đề không nhận thời lượng luyện nhanh.")
    if mode == "quick":
        option = next((item for item in practice_options(content) if item["durationMinutes"] == duration_minutes), None)
        if not option or not option["available"]:
            raise ValueError("Thời lượng luyện nhanh không phù hợp với đề này.")
        target = option["targetQuestionCount"]
        units = choose_groups(groups(content), target, rng)
        duration = duration_minutes * 60
    else:
        units = groups(content)
        duration = content["exam"]["duration_seconds"]
    question_shuffle = (mode == "quick" and available["shuffleQuestionsAvailable"]
                        if shuffle_questions is None else shuffle_questions)
    option_shuffle = (mode == "quick" and available["shuffleOptionsAvailable"]
                      if shuffle_options is None else shuffle_options)
    if question_shuffle and not available["shuffleQuestionsAvailable"]:
        raise ValueError("Đề chưa được duyệt để trộn thứ tự câu hỏi.")
    if option_shuffle and not available["shuffleOptionsAvailable"]:
        raise ValueError("Đề chưa được duyệt để đảo thứ tự đáp án.")
    if question_shuffle:
        rng.shuffle(units)
        selected = [q for unit in units for q in unit]
    else:
        ids = {q["id"] for unit in units for q in unit}
        selected = [q for q in content["questions"] if q["id"] in ids]
    orders = {}
    for question in selected:
        ids = [option["id"] for option in question["options"]]
        if option_shuffle and can_shuffle_question_options(question):
            rng.shuffle(ids)
        orders[question["id"]] = ids
    return {"algorithm": "grouped-v1", "mode": mode, "durationSeconds": duration,
            "originalQuestionCount": len(content["questions"]),
            "questionIds": [q["id"] for q in selected], "optionIds": orders,
            "shuffleQuestions": bool(question_shuffle), "shuffleOptions": bool(option_shuffle)}


def attempt_content(attempt, version):
    configuration = getattr(attempt, "configuration", None)
    if configuration is None:
        return version.content
    original = {q["id"]: q for q in version.content["questions"]}
    selected = []
    for question_id in configuration["questionIds"]:
        question = original[question_id]
        choices = {option["id"]: option for option in question["options"]}
        selected.append({**question, "options": [choices[option_id] for option_id in configuration["optionIds"][question_id]]})
    passages = {q.get("passage_id") for q in selected}
    return {**version.content, "questions": selected,
            "passages": [p for p in version.content["passages"] if p["id"] in passages]}


def public_practice(attempt, version):
    configuration = getattr(attempt, "configuration", None)
    count = len(configuration["questionIds"]) if configuration else len(version.content["questions"])
    original = len(version.content["questions"])
    return {"mode": configuration["mode"] if configuration else "full",
            "durationSeconds": int(attempt.ends_at - attempt.started_at),
            "originalQuestionCount": original, "selectedQuestionCount": count,
            "percentage": round(100 * count / original, 1),
            "shuffleQuestions": configuration["shuffleQuestions"] if configuration else False,
            "shuffleOptions": configuration["shuffleOptions"] if configuration else False}
