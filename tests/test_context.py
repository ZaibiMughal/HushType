from hushtype import context


def test_extract_terms_keeps_names_and_skips_ordinary_words():
    text = (
        "Review the changes in flowlocal before we push HushType to "
        "GitHub. Supabase emails are installed. Ask Priya about mlx-whisper "
        "and the follow-up on the API."
    )
    terms = context.extract_terms(text)
    for want in ("flowlocal", "HushType", "GitHub", "Supabase", "Priya", "mlx-whisper"):
        assert want in terms
    for skip in ("Review", "changes", "installed", "follow-up", "API"):
        assert skip not in terms


def test_extract_terms_most_recent_first_without_duplicates():
    terms = context.extract_terms("Airtable then Notion then airtable")
    assert terms[0].lower() == "airtable" and len(terms) == len(
        set(t.lower() for t in terms)
    )


def test_extract_terms_respects_limit():
    text = " ".join(f"Proj{i}x" for i in range(100))
    assert len(context.extract_terms(text, limit=5)) == 5


TERMS = ["HushType", "flowlocal", "Supabase", "Ollama", "mlx-whisper"]


def test_snap_joins_split_names():
    assert (
        context.snap("Push the hush type changes to the flow local repo.", TERMS)
        == "Push the HushType changes to the flowlocal repo."
    )


def test_snap_fixes_near_misspellings():
    assert (
        context.snap("Open superbase and check olama.", TERMS)
        == "Open Supabase and check Ollama."
    )
    assert context.snap("Build mlx whisper.", TERMS) == "Build mlx-whisper."


def test_snap_never_changes_ordinary_words():
    text = "The project is fine. Supper based on rice, notion is good."
    assert context.snap(text, [*TERMS, "Notion"]) == text


def test_snap_without_terms_is_a_no_op():
    assert context.snap("hello there", []) == "hello there"


def test_page_text_is_read_within_its_budget(monkeypatch):
    # a fake accessibility tree: window > group > web area > texts
    tree = {
        "win": ("AXWindow", None, ["group"]),
        "group": ("AXGroup", None, ["area"]),
        "area": ("AXWebArea", None, ["h", "p1", "p2"]),
        "h": ("AXHeading", "Project Zentrix", []),
        "p1": ("AXStaticText", "Deploy Kubrix on Vercel", []),
        "p2": ("AXStaticText", "Check your email", []),
    }

    def attr(node, name):
        role, value, kids = tree[node]
        return {"AXRole": role, "AXValue": value, "AXChildren": kids}.get(name)

    monkeypatch.setattr(context, "_attr", attr)
    text = context._page_text("win")
    assert text == "Project Zentrix\nDeploy Kubrix on Vercel\nCheck your email"
    assert context.extract_terms(text) == ["Vercel", "Kubrix", "Zentrix"]
    monkeypatch.setattr(context, "_PAGE_NODES", 2)
    assert context._page_text("win") == ""  # budget spent before the page
