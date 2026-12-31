"""A macro from an included file, called between DI Studio's steps."""

# What makes a job DI Studio's: a step header.
_HEADER = "/*===*\n * Step:      Work it out      *\n *===*/\n"


def _step(assignment: str) -> str:
    return (
        "data MART.OUT;\n"
        "   set SRC.ONE;\n"
        f"   {assignment};\n"
        "   keep z;\n"
        "run;\n"
    )


_MACRO = (
    "%macro between;\n"
    "data MART.MID;\n"
    "   set MART.OUT;\n"
    "   keep z;\n"
    "run;\n"
    "%mend;\n"
)


def _job(included: str) -> str:
    return (
        _HEADER
        + f'%include "{included}";\n'
        + _step("z = amt")
        + "%between;\n"
        + _step("z = amt").replace("MART.OUT", "MART.LAST")
    )


def _tables_fed(parsed: dict) -> set[str]:
    columns = {c["id"]: c["table_id"] for c in parsed["columns"]}
    names = {t["id"]: t["name"].upper() for t in parsed["tables"]}
    return {
        names[columns[h["mart_column_id"]]] for h in parsed["lineage_chain"]
    }


def test_an_included_macro_called_between_steps_gives_its_hops(
    parse_jobs, tmp_path
):
    (tmp_path / "code").mkdir()
    (tmp_path / "code" / "defs.inc").write_text(_MACRO)
    parsed = parse_jobs({"JOB_A": _job("defs.inc")})
    assert "MID" in _tables_fed(parsed)


def test_an_included_macro_that_cannot_be_read_is_a_gap(parse_jobs):
    parsed = parse_jobs({"JOB_A": _job("nowhere.inc")})
    said = " ".join(f["context"] for f in parsed["flags"])
    assert "between" in said.lower()
