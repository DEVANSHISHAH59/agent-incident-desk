"""Turn an agent log into a list of turns: {"n", "speaker", "text"}.

Understands the log formats of the seven frameworks in MAST-Data, this project's own JSON
traces, JSON lists of {role, content}, and plain "Name: text" transcripts.
"""
import ast
import json
import re

MAX_TURNS = 600
MAX_TURN_CHARS = 6000

# One alternation; whichever named group matches gives the speaker.
_BOUNDARY = re.compile(
    r"^(?:"
    r"\[20[\d\- :]+INFO\] (?P<chatdev>[A-Z][\w ]{2,40}): \*\*.*"                 # ChatDev
    r"|-{8,} (?P<magentic>[A-Za-z]\w{2,40}) -{8,}"                               # Magentic-One
    r"|(?P<appworld>(?:Response from|Message to) [\w ]{2,40}|Code Execution Output)\s*$"  # AppWorld
    r"|\s*HyperAgent_\S+ - INFO - (?P<hyper>[\w\-]+(?:->[\w\-]+|'s Response)):"   # HyperAgent
    r"|20[\d\- :.]+\| \w+\s*\| (?P<manus>app\.[\w.]+):\S+ - "                     # OpenManus
    r"|(?P<plain>[A-Z][A-Za-z]{2,20}(?:[ _\-]?[A-Z]?[A-Za-z0-9]{1,20}){0,2}):(?= |$)"  # MetaGPT, transcripts
    r")", re.M)
_AG2_BLOCK = re.compile(r"^\s{4,8}content:(.*?)^\s{4,8}role: (\w+)\s*\n(?:\s{4,8}name: (\S+))?", re.M | re.S)
# Metadata that states the answer or the verdict. The detector must never see it.
_LEAKS = re.compile(r"^[ \t]*(?:correct|answer|given|seed_answer|seed_solution|seed_question|perturbation_type)\s*:.*$",
                    re.M | re.I)
# Bookkeeping lines that no agent wrote: ChatDev settings tables, OpenManus token counts and tool set-up, MetaGPT headers.
_PLUMBING = re.compile(r"System: \| Parameter|System: \*\*\[|app\.llm: Token usage|ACTION: metagpt|"
                       r"app\.agent\.\w+: (?:\W*Activating tool|\W*Tools being prepared|\W*\w+ selected \d+ tools|Executing step)")
_NOT_SPEAKERS = {"Note", "Example", "Output", "Input", "Error", "Warning", "Step", "Problem", "Query", "Args",
                 "Returns", "Thought", "Action", "Timestamp", "File", "Traceback", "Usage", "Description", "Title",
                 "Address", "Raises", "Features", "Installation", "Requirements", "Test", "Tests", "Result"}


def _turn(speaker, text):
    return {"speaker": speaker.strip(), "text": text.strip()[:MAX_TURN_CHARS]}


def _from_json(obj):
    if isinstance(obj, dict):
        obj = obj.get("steps") or obj.get("messages") or obj.get("trajectory") or obj.get("history")
    if not isinstance(obj, list) or not all(isinstance(x, dict) for x in obj):
        return None
    out = []
    for s in obj:
        who = s.get("name") or s.get("speaker") or s.get("role") or "agent"
        text = s.get("content") or ""
        if s.get("type") == "tool_call":
            text = f"calls {s.get('tool')} with {json.dumps(s.get('args', {}), ensure_ascii=False)}"
        elif isinstance(s.get("result"), dict):
            text = f"{s['result'].get('status', '')}: {s['result'].get('content', '')}"
        out.append(_turn(str(who), text if isinstance(text, str) else json.dumps(text, ensure_ascii=False)))
    return out


def _strip_chatdev(raw):
    """ChatDev repeats its company prompt in front of every reply and mixes in server lines. Left in, every
    healthy run looks like a loop, and the prompt pushes the actual reply past the length cap."""
    raw = re.sub(r"^\[20[\d\- :]+INFO\] (?:flask app|HTTP Request|\*\*\[OpenAI_Usage)[^\n]*$|"
                 r"^(?:prompt_tokens|completion_tokens|total_tokens|cost): [^\n]*$", "", raw, flags=re.M)
    return re.sub(r"^\[ChatDev is a software company.*?\]\n\n", "", raw, flags=re.M | re.S)


def _from_ag2_dicts(raw):
    """AG2 also writes turns as Python dicts in a row: {'content': [...], 'role': ..} {'content': ..."""
    try:
        items = ast.literal_eval("[" + re.sub(r"\}\s+\{(?=['\"]content['\"]:)", "}, {", raw) + "]")
    except (ValueError, SyntaxError, MemoryError, RecursionError):
        return None
    if not items or not all(isinstance(x, dict) for x in items):
        return None
    return [_turn(str(x.get("name") or x.get("role") or "agent"),
                  "\n".join(map(str, x["content"])) if isinstance(x.get("content"), list) else str(x.get("content", "")))
            for x in items]


def parse(raw: str) -> list[dict]:
    raw = raw.strip()
    turns = None
    if raw[:1] in "[{":
        try:
            turns = _from_json(json.loads(raw))
        except ValueError:
            turns = None
    if turns is None and re.match(r"\{'content':", raw):
        turns = _from_ag2_dicts(raw)
    if turns is None:
        ag2 = _AG2_BLOCK.findall(raw) if "trajectory:" in raw[:6000] else []
        if len(ag2) >= 2:
            turns = [_turn(name or role, body) for body, role, name in ag2]
        else:
            raw = _LEAKS.sub("", raw)
            if "ChatDev" in raw[:3000]:
                raw = _strip_chatdev(raw)
            marks = [(m, m.lastgroup, m[m.lastgroup]) for m in _BOUNDARY.finditer(raw)]
            # A log has one format. Without this, "Requirement already satisfied: numpy" in a Magentic-One
            # setup log, or "Task:" inside a ChatDev prompt, counts as an agent speaking.
            styles = [g for _, g, _ in marks if g != "plain"]
            style = max(set(styles), key=styles.count) if len(styles) >= 2 else "plain"
            marks = [(m, w) for m, g, w in marks if g == style and w.split()[0] not in _NOT_SPEAKERS]
            turns = [_turn(w, raw[m.end():(marks[i + 1][0].start() if i + 1 < len(marks) else len(raw))])
                     for i, (m, w) in enumerate(marks)]
            if len(turns) < 2:
                turns = [_turn("log", p) for p in re.split(r"\n\s*\n", raw)]
    turns = [t for t in turns if t["text"] and not _PLUMBING.match(t["speaker"] + ": " + t["text"])]
    if len(turns) > MAX_TURNS:  # keep the start and the end, where tasks and outcomes are
        turns = turns[:MAX_TURNS // 2] + turns[-MAX_TURNS // 2:]
    return [{"n": i, **t} for i, t in enumerate(turns, 1)]
