"""Symptom branch: turn a free-text history into structured clinical signals.

A transparent lexicon-and-rules parser. Each match records whether it is
negated ("no fever", "denies cough"), plus any duration or severity cue near
it. The output feeds the fusion step as log-odds nudges per pathology and as
human-readable risk flags.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

# id -> (display label, patterns, {pathology: log-odds shift when present})
LEXICON = {
    "fever": ("Fever", [r"\bfevers?\b", r"\bfebrile\b", r"\btemperature of 3[89]", r"\bpyrexia\b", r"\bchills\b", r"\brigors?\b"],
              {"pneumonia": 1.1, "consolidation": 0.7, "edema": -0.3, "cardiomegaly": -0.2}),
    "cough": ("Cough", [r"\bcough(?:ing)?\b"],
              {"pneumonia": 0.4, "nodule": 0.3, "mass": 0.4, "edema": 0.2}),
    "productive_cough": ("Productive cough", [r"\bproductive cough\b", r"(?<!streaked )(?<!blood in )(?<!blood in the )\bsputum\b", r"\bphlegm\b", r"\bmucus\b"],
                         {"pneumonia": 0.9, "consolidation": 0.6}),
    "dyspnea": ("Shortness of breath", [r"\bshortness of breath\b", r"\bbreathless(?:ness)?\b", r"\bdyspn(?:o)?ea\b",
                                        r"\bSOB\b", r"\bdifficulty breathing\b", r"\bout of breath\b", r"\bshort of breath\b"],
                {"pneumonia": 0.4, "effusion": 0.6, "edema": 0.7, "pneumothorax": 0.6, "cardiomegaly": 0.3}),
    "orthopnea": ("Orthopnoea", [r"\bortho?pn(?:o)?ea\b", r"\b\d+ pillows?\b", r"\bpillows? to sleep\b", r"\bcan'?t lie flat\b"],
                  {"edema": 1.3, "cardiomegaly": 0.9, "effusion": 0.5}),
    "pnd": ("Night-time breathlessness", [r"\bgasping for air\b", r"\bparoxysmal nocturnal\b", r"\bPND\b",
                                           r"\bwakes? (?:up )?(?:at night )?(?:gasping|breathless)"],
            {"edema": 1.2, "cardiomegaly": 0.8}),
    "leg_swelling": ("Ankle or leg swelling", [r"\b(?:ankle|leg|foot|feet|peripheral) (?:swelling|oedema|edema)\b",
                                                r"\bswollen (?:ankles?|legs?|feet)\b", r"\bpedal (?:oedema|edema)\b"],
                     {"cardiomegaly": 0.9, "edema": 0.9, "effusion": 0.5}),
    "chest_pain": ("Chest pain", [r"\bchest pain\b", r"\bchest tightness\b", r"\bthoracic pain\b"],
                   {"pneumonia": 0.3, "pneumothorax": 0.7, "effusion": 0.3}),
    "pleuritic": ("Pleuritic pain", [r"\bpleuritic\b", r"\bpain on (?:deep )?(?:breathing|inspiration)\b",
                                     r"\bsharp pain (?:when|on) breathing\b"],
                  {"pneumonia": 0.8, "effusion": 0.6, "pneumothorax": 0.6, "consolidation": 0.5}),
    "hemoptysis": ("Haemoptysis", [r"\bh(?:a)?emoptysis\b", r"\bcough(?:ing)?(?: up)? blood\b", r"\bblood[- ]streaked\b",
                                    r"\bblood in (?:the )?sputum\b"],
                  {"nodule": 1.1, "mass": 1.4, "pneumonia": 0.3}),
    "weight_loss": ("Weight loss", [r"\bweight loss\b", r"\blost \d+\s?(?:kg|kilos?|lbs?|pounds?)\b",
                                    r"\bunintentional(?:ly)? (?:lost|weight)\b"],
                    {"nodule": 0.9, "mass": 1.2}),
    "night_sweats": ("Night sweats", [r"\bnight sweats?\b"], {"nodule": 0.3, "mass": 0.4, "consolidation": 0.2}),
    "smoker": ("Smoking history", [r"\bsmok(?:er|ing|ed|es)\b", r"\bpack[- ]years?\b", r"\bcigarettes?\b"],
               {"nodule": 0.7, "mass": 0.9, "emphysema": 1.0, "pneumonia": 0.2}),
    "wheeze": ("Wheeze", [r"\bwheez(?:e|ing)\b"], {"emphysema": 0.6, "edema": 0.2}),
    "trauma": ("Recent chest trauma", [r"\bchest trauma\b", r"\bfall onto the chest\b", r"\brib fracture\b"],
               {"pneumothorax": 1.0, "fracture": 1.2}),
    "sudden_onset": ("Sudden onset", [r"\bsudden(?:ly)?\b", r"\babrupt(?:ly)?\b"], {"pneumothorax": 0.8}),
    "hypertension": ("Hypertension", [r"\bhypertension\b", r"\bhigh blood pressure\b"], {"cardiomegaly": 0.6, "edema": 0.3}),
    "anosmia": ("Loss of taste or smell", [r"\banosmia\b", r"\bageusia\b", r"\bloss of (?:the )?(?:sense of )?(?:taste|smell)\b",
                                          r"\blost (?:my |his |her |their )?(?:sense of )?(?:taste|smell)\b", r"\b(?:taste|smell) (?:loss|lost)\b",
                                          r"\bcan'?t (?:taste|smell)\b"], {}),
    "covid_contact": ("COVID-19 exposure or positive test",
                      [r"\bpositive\b[^.;,]{0,30}\b(?:covid|sars-cov-2|coronavirus)", r"\b(?:covid|sars-cov-2|coronavirus)(?:-19)?\b[^.;,]{0,12}\bpositive\b",
                       r"\b(?:contact|exposure|exposed|household member|outbreak)\b[^.;,]{0,30}\b(?:covid|sars-cov-2|coronavirus)",
                       r"\bcovid(?:-19)?\s+(?:infection|pneumonia|exposure|contact|case)\b", r"\bdiagnosed with (?:covid|sars-cov-2)"], {}),
    "myalgia": ("Muscle aches", [r"\bmyalgias?\b", r"\bbody aches?\b", r"\bmuscle (?:aches?|pains?)\b", r"\bachy\b"], {}),
    "dry_cough": ("Dry cough", [r"\bdry cough\b", r"\bnon-?productive cough\b", r"\bunproductive cough\b", r"\bhacking cough\b"], {}),
    "sore_throat": ("Sore throat", [r"\bsore throat\b", r"\bodynophagia\b"], {}),
    "cardiac_hx": ("Cardiac history", [r"\bheart failure\b", r"\bcardiomyopathy\b", r"\bmyocardial infarction\b", r"\bMI\b"],
                   {"cardiomegaly": 1.0, "edema": 0.8}),
}

NEGATORS = (r"(?:\bno\b|\bnot\b|\bdenies\b|\bdenied\b|\bdenying\b|\bwithout\b|\bnegative for\b|\babsence of\b|\bfree of\b|\bfree from\b|"
            r"\bnever\b|\bno history of\b|\bno signs? of\b|\bno evidence of\b|\bno complaints? of\b|\bnot complaining of\b|\bnil\b|"
            r"\bno longer\b|\bruled out\b|\brule out\b|\bdoes ?n[o']t have\b|\bhas ?n[o']t had\b|\bnone of\b|-ve\b)")
# a clause ends at punctuation or at a word that starts a new statement ("no fever, has a cough")
CLAUSE_BREAK = re.compile(r"[.;:!?\n]|\bbut\b|\bhowever\b|\bexcept\b|\balthough\b|\bthough\b|\bhas\b|\bhave\b|\bhad\b|\breports?\b|"
                          r"\bcomplain(?:s|ing)? of\b|\bpresents? with\b|\bexperiencing\b|\bnow\b|\bhowever\b")
# symptoms the patient is described as free of, without a separate negating word
NEG_PATTERNS = {
    "fever": [r"\bafebrile\b", r"\bapyrexial\b"],
    "covid_contact": [r"\bnegative\b[^.;,]{0,30}\b(?:covid|sars-cov-2|coronavirus)", r"\b(?:covid|sars-cov-2|coronavirus)(?:-19)?\b[^.;,]{0,12}\bnegative\b"],
}
AFTER_NEG = re.compile(r"\s*(?:[:\-]\s*)?(?:was |is |were |has |have |now )?(?:absent|denied|negative|neg\b|nil|none|no\b|resolved|settled|"
                       r"not present|not reported|not a feature|ruled out|-ve)", re.I)
SEVERITY = [(r"\bsevere(?:ly)?\b|\bmarked\b|\bintense\b", "severe"), (r"\bmoderate\b", "moderate"),
            (r"\bmild\b|\bslight\b", "mild"), (r"\bworsening\b|\bprogressive\b|\bincreasing\b", "worsening")]
DURATION = re.compile(r"(?:for|over|since|past|last|x)\s+(?:about |around |roughly )?(\d+(?:\.\d+)?|a|one|two|three|four|five|six|seven|several)\s*"
                      r"(hours?|days?|weeks?|months?|years?)", re.I)
WORDNUM = {"a": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "several": 3}


@dataclass
class Signal:
    id: str
    label: str
    present: bool
    snippet: str
    severity: str | None = None
    duration_days: float | None = None
    duration_text: str | None = None
    source: str = "rules"
    score: float | None = None


@dataclass
class SymptomResult:
    signals: list = field(default_factory=list)
    flags: list = field(default_factory=list)
    shifts: dict = field(default_factory=dict)  # pathology -> list of (signal label, shift)
    age: int | None = None
    sex: str | None = None
    duration_days: float | None = None


def _clause_before(text: str, start: int) -> str:
    chunk = text[max(0, start - 90):start]
    parts = CLAUSE_BREAK.split(chunk)
    return parts[-1] if parts else chunk


NEW_STATEMENT = re.compile(r"\b(?:for|since|over|x)\s+(?:about |around )?(?:\d+|a|one|two|three|four|five|six|seven|several)\b|\bdays?\b|\bweeks?\b|\bwith\b", re.I)


AFFIRM = re.compile(r"\b(?:with|has|have|having|reports?|reporting|complains? of|complaining of|positive for|presents? with)\b", re.I)


def _negated(text: str, start: int, end: int) -> bool:
    """True when the symptom at text[start:end] is said to be absent: "no fever", "denies cough", "fever: none", "afebrile".

    A negator reaches back over a comma-separated list ("no fever, chills or cough") but not into a new statement
    ("no fever, cough for 3 days": the cough is real because the next words give a duration)."""
    before = _clause_before(text, start)
    tail = text[end:end + 40]
    if AFTER_NEG.match(tail):
        return True
    segs = before.split(",")
    # walk back over list items; each must be a bare item (three words or fewer) for the negator to carry over
    for i in range(len(segs) - 1, -1, -1):
        seg = " ".join(segs[i].split()[-6:])
        if re.search(NEGATORS, seg, re.I):
            if i == len(segs) - 1:
                return True
            # the negator sits in an earlier list item: it only reaches this symptom if the symptom is a bare list item
            if AFFIRM.search(",".join(segs[i + 1:])):
                return False
            own = text[end:end + 30]
            return not NEW_STATEMENT.search(re.split(r"[.;,]", own)[0])
        if len(segs[i].split()) > 3 and i != len(segs) - 1:
            return False
    return False


DURATION_OF = re.compile(r"(\d+(?:\.\d+)?)\s*(hours?|days?|weeks?|months?|years?)\s+of\b", re.I)


def _duration(window: str):
    m = DURATION.search(window) or DURATION_OF.search(window)
    if not m:
        return None, None
    raw, unit = m.group(1).lower(), m.group(2).lower()
    n = float(raw) if raw.replace(".", "", 1).isdigit() else float(WORDNUM.get(raw, 1))
    days = n * (1 / 24 if unit.startswith("hour") else 1 if unit.startswith("day") else 7 if unit.startswith("week")
                else 30 if unit.startswith("month") else 365)
    return days, f"{m.group(1)} {unit}"


def parse(text: str, age: int | None = None, sex: str | None = None, reader=None) -> SymptomResult:
    text = (text or "").strip()
    res = SymptomResult(age=age, sex=(sex or None))
    if not text:
        return res

    m = re.search(r"\b(\d{1,3})[- ]?(?:year|yr|y)[- ]?(?:s)?[- ]?old\b|\b(\d{1,3})\s?(?:y/?o|yo)\b", text, re.I)
    if m and res.age is None:
        res.age = int(m.group(1) or m.group(2))
    if res.sex is None:
        if re.search(r"\b(woman|female|she|her|girl)\b", text, re.I):
            res.sex = "F"
        elif re.search(r"\b(man|male|he|his|boy)\b", text, re.I):
            res.sex = "M"

    seen = set()
    for sid, (label, pats, _) in LEXICON.items():
        for pat in pats:
            for mt in re.finditer(pat, text, re.I):
                if sid in seen:
                    break
                neg = _negated(text, mt.start(), mt.end())
                if sid == "smoker" and re.search(r"\b(ex|former|non|never)[- ]?smok", text[max(0, mt.start() - 12):mt.end()], re.I):
                    neg = neg or bool(re.search(r"non|never", text[max(0, mt.start() - 12):mt.end()], re.I))
                win = text[max(0, mt.start() - 40):mt.end() + 60]
                sev = next((s for p, s in SEVERITY if re.search(p, win, re.I)), None)
                dd, dt = _duration(text[max(0, mt.start() - 22):mt.end() + 60]) if not neg else (None, None)
                lo, hi = max(0, mt.start() - 25), min(len(text), mt.end() + 25)
                res.signals.append(Signal(sid, label, not neg, "…" + text[lo:hi].strip() + "…", sev, dd, dt))
                seen.add(sid)
        for pat in NEG_PATTERNS.get(sid, []):
            mt = re.search(pat, text, re.I)
            if mt and sid not in seen:
                lo, hi = max(0, mt.start() - 25), min(len(text), mt.end() + 25)
                res.signals.append(Signal(sid, label, False, "…" + text[lo:hi].strip() + "…"))
                seen.add(sid)
    if reader is not None and reader.available:
        res.signals.extend(reader.extra(text, set(seen)))
    # a productive cough implies a cough
    ids = {s.id: s for s in res.signals}
    present = {k for k, s in ids.items() if s.present}
    res.duration_days = max([s.duration_days for s in ids.values() if s.present and s.duration_days] or [0]) or None

    for sid in present:
        label = LEXICON[sid][0]
        for path, shift in LEXICON[sid][2].items():
            res.shifts.setdefault(path, []).append((label, shift))
    # absent symptoms push the other way a little (fever absent argues against infection)
    for sid, s in ids.items():
        if not s.present and sid in ("fever", "productive_cough", "dyspnea", "orthopnea"):
            for path, shift in LEXICON[sid][2].items():
                if shift > 0.5:
                    res.shifts.setdefault(path, []).append((f"No {s.label.lower()}", -0.35 * shift))

    # age and sex priors
    if res.age is not None:
        if res.age >= 60:
            for p, v in (("cardiomegaly", 0.4), ("nodule", 0.4), ("mass", 0.4), ("pneumonia", 0.3), ("effusion", 0.2)):
                res.shifts.setdefault(p, []).append((f"Age {res.age}", v))
        elif res.age < 30:
            for p, v in (("nodule", -0.7), ("mass", -0.9), ("cardiomegaly", -0.4)):
                res.shifts.setdefault(p, []).append((f"Age {res.age}", v))

    res.flags = _flags(res, ids, present)
    return res


def _flags(res: SymptomResult, ids: dict, present: set) -> list:
    flags = []

    def add(level, title, why):
        flags.append({"level": level, "title": title, "why": why})

    if "hemoptysis" in present:
        add("high", "Haemoptysis reported",
            "Coughing blood needs a cause. Lung cancer, tuberculosis, bronchiectasis and pulmonary embolism are on the list.")
    if {"weight_loss", "cough"} <= present or {"weight_loss", "night_sweats"} <= present:
        long = ((ids.get("cough") and ids["cough"].duration_days) or 0) >= 21
        add("high" if ("smoker" in present or long) else "medium", "Constitutional symptoms with cough",
            "Weight loss, night sweats and a cough lasting weeks point toward malignancy or tuberculosis until shown otherwise.")
    if {"fever", "cough"} <= present or {"fever", "productive_cough"} <= present:
        add("medium", "Acute infective picture",
            "Fever with a cough, especially with sputum or pleuritic pain, fits lower respiratory tract infection.")
    if {"orthopnea", "pnd", "leg_swelling"} & present and ("dyspnea" in present or "orthopnea" in present):
        add("medium", "Heart-failure pattern",
            "Orthopnoea, night-time breathlessness or ankle swelling with breathlessness suggest fluid overload.")
    if "chest_pain" in present and "sudden_onset" in present:
        add("high", "Sudden chest pain or breathlessness",
            "Think pneumothorax and pulmonary embolism. A film that looks clear does not exclude embolism.")
    if res.age is not None and res.age >= 65 and "fever" in present:
        add("medium", "Older adult with fever", "Older patients can look well and still deteriorate quickly with pneumonia.")
    cd = ids["cough"].duration_days if "cough" in ids else None
    if cd and cd >= 21 and "cough" in present:
        add("medium", "Cough for three weeks or more", "A persistent cough warrants imaging follow-up and a tuberculosis and malignancy review.")
    return flags
