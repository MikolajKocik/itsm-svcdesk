# ai-generated: 100% - implemented P-14..P-23 SARIF to confusion matrix logic with Gemini
"""bakeoff.py - scanner SARIF + a labels file -> a per-tool confusion matrix (CI-SPEC.md P-23).

Standard library only - runs as `python3 -S -E bakeoff.py`.

    python3 bakeoff.py --labels labels.json a.sarif b.sarif > bakeoff.json
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.parse

COURSE_CLASSES: dict[str, set[int]] = {
    "secret": {259, 260, 321, 798},
    "injection": {74, 77, 78, 79, 80, 88, 89, 90, 91, 94, 95, 96, 611, 776, 917, 943, 1336},
    "deserialization": {502},
    "weak-crypto": {261, 326, 327, 328, 330, 331, 338, 759, 760, 916},
    "insecure-transport": {295, 297, 319, 322, 757},
    "path-traversal": {22, 23, 35, 36, 73},
    "ssrf": {918},
    "vulnerable-dependency": {937, 1035, 1104, 1395},
    "misconfiguration": {16, 215, 250, 489, 668, 732, 1188},
    "access-control": {284, 285, 639, 862, 863},
}

_CWE_TO_CLASSES: dict[int, list[str]] = {}
for _cls, _cwes in COURSE_CLASSES.items():
    for _cwe in _cwes:
        _CWE_TO_CLASSES.setdefault(_cwe, []).append(_cls)

_TOOL_ID_CLEAN_RE = re.compile(r"[^a-z0-9]+")
_CWE_TAG_RE = re.compile(r"(?<![A-Za-z0-9])[Cc][Ww][Ee]-([0-9]+)")
_TOKEN_RE = re.compile(r"[A-Za-z0-9._-]+")
_PEP503_RE = re.compile(r"[-_.]+")

_SEMGREP_NAMES = {
    "semgrep",
    "semgrep oss",
    "semgrep ce",
    "semgrep community edition",
    "semgrep pro",
}


def _is_json_int(val: object) -> bool:
    return isinstance(val, int) and not isinstance(val, bool)


def _tool_id(run: dict) -> str:
    """P-15: Determine tool id from a SARIF run object."""
    tool = run.get("tool")
    if not isinstance(tool, dict):
        return "unknown"
    driver = tool.get("driver")
    if not isinstance(driver, dict):
        return "unknown"
    name = driver.get("name")
    if not isinstance(name, str):
        return "unknown"
    stripped = name.strip()
    lower = stripped.lower()
    if lower in ("trivy", "grype", "osv-scanner", "gitleaks"):
        return lower
    if lower in _SEMGREP_NAMES:
        return "semgrep"
    cleaned = _TOOL_ID_CLEAN_RE.sub("-", lower).strip("-")
    return cleaned if cleaned else "unknown"


def _extract_path_in_set(uri: str, set_root: str) -> str | None:
    """P-17: Decode URI and return normalized path starting at the last component equal to set_root."""
    decoded = urllib.parse.unquote(uri)
    if decoded[:7].lower() == "file://":
        decoded = decoded[7:]
    if decoded.startswith("./"):
        decoded = decoded[2:]
    parts = decoded.split("/")
    if set_root not in parts:
        return None
    last_idx = len(parts) - 1 - parts[::-1].index(set_root)
    return "/".join(parts[last_idx:])


def _extract_lines(phys: dict) -> tuple[int | None, int | None]:
    """P-18: Extract (start_line, end_line) from physicalLocation."""
    region = phys.get("region")
    if not isinstance(region, dict):
        return None, None
    sl = region.get("startLine")
    if not (_is_json_int(sl) and sl >= 1):
        return None, None
    el = region.get("endLine")
    if _is_json_int(el) and el >= sl:
        return sl, el
    return sl, sl


def _get_tags(obj: dict | None) -> list[str]:
    if not isinstance(obj, dict):
        return []
    props = obj.get("properties")
    if not isinstance(props, dict):
        return []
    tags = props.get("tags")
    if not isinstance(tags, list):
        return []
    return [t for t in tags if isinstance(t, str)]


def _find_rule(driver: dict | None, rule_id: str | None) -> dict | None:
    """P-19: First entry of tool.driver.rules[] whose id equals ruleId."""
    if not isinstance(driver, dict) or not isinstance(rule_id, str):
        return None
    rules = driver.get("rules")
    if not isinstance(rules, list):
        return None
    for entry in rules:
        if isinstance(entry, dict) and entry.get("id") == rule_id:
            return entry
    return None


def _result_classes(res: dict, rule: dict | None, tool_id: str) -> set[str]:
    """P-19: Determine weakness classes for a SARIF result."""
    # (a) result's own properties.class
    props = res.get("properties")
    if isinstance(props, dict):
        prop_cls = props.get("class")
        if isinstance(prop_cls, str) and prop_cls in COURSE_CLASSES:
            return {prop_cls}

    # (b) by tool
    if tool_id == "gitleaks":
        return {"secret"}
    if tool_id in ("grype", "osv-scanner"):
        return {"vulnerable-dependency"}
    if tool_id == "trivy":
        trivy_classes: set[str] = set()
        for tag in _get_tags(rule):
            t_low = tag.lower()
            if t_low == "vulnerability":
                trivy_classes.add("vulnerable-dependency")
            elif t_low == "secret":
                trivy_classes.add("secret")
            elif t_low == "misconfiguration":
                trivy_classes.add("misconfiguration")
        if trivy_classes:
            return trivy_classes

    # (c) CWE tags on the result or its rule
    cwe_classes: set[str] = set()
    for tag in _get_tags(res) + _get_tags(rule):
        for match in _CWE_TAG_RE.finditer(tag):
            cwe_num = int(match.group(1))
            for cls_name in _CWE_TO_CLASSES.get(cwe_num, ()):
                cwe_classes.add(cls_name)
    if cwe_classes:
        return cwe_classes

    # (d) otherwise other
    return {"other"}


def _pep503_normalize(name: str) -> str:
    return _PEP503_RE.sub("-", name.lower())


def _message_tokens(res: dict) -> set[str]:
    msg = res.get("message")
    if not isinstance(msg, dict):
        return set()
    text = msg.get("text")
    if not isinstance(text, str):
        return set()
    tokens: set[str] = set()
    for raw in _TOKEN_RE.findall(text):
        trimmed = raw.strip("._-")
        if trimmed:
            tokens.add(_pep503_normalize(trimmed))
    return tokens


def _matches_defect(
    res_file: str,
    res_classes: set[str],
    res_start: int | None,
    res_end: int | None,
    res_tokens: set[str],
    defect: dict,
) -> bool:
    """P-20: Check whether a result in the set matches a labelled defect."""
    if res_file != defect.get("file"):
        return False
    d_class = defect.get("class")
    if d_class not in res_classes:
        return False
    if d_class == "vulnerable-dependency":
        pkg = defect.get("package")
        if not isinstance(pkg, str):
            return False
        pkg_trimmed = pkg.strip("._-")
        if not pkg_trimmed:
            return False
        return _pep503_normalize(pkg_trimmed) in res_tokens
    if res_start is None or res_end is None:
        return False
    return res_start <= defect["end_line"] and defect["start_line"] <= res_end


def confusion_matrix(labels: dict, sarif_documents: list[dict]) -> dict:
    """The matrix of P-21 and P-22 for the labels (P-14) and the parsed SARIF documents."""
    set_root: str = labels["set"]
    defects: list[dict] = labels.get("defects", [])
    num_defects = len(defects)

    # Map tool_id -> list of parsed in-set results
    tool_results: dict[str, list[dict]] = {}

    for doc in sarif_documents:
        if not isinstance(doc, dict):
            continue
        runs = doc.get("runs")
        if not isinstance(runs, list):
            continue
        for run in runs:
            if not isinstance(run, dict):
                continue
            tid = _tool_id(run)
            tool_results.setdefault(tid, [])

            tool_obj = run.get("tool")
            driver = tool_obj.get("driver") if isinstance(tool_obj, dict) else None
            results = run.get("results")
            if not isinstance(results, list):
                continue

            for res in results:
                if not isinstance(res, dict):
                    continue
                # P-16: kind must be absent, null or "fail"
                kind = res.get("kind")
                if kind is not None and kind != "fail":
                    continue
                # P-16: suppressions must be absent, null or empty
                supps = res.get("suppressions")
                if supps:
                    continue
                # P-16: first location's physicalLocation.artifactLocation.uri
                locs = res.get("locations")
                if not isinstance(locs, list) or not locs:
                    continue
                loc0 = locs[0]
                if not isinstance(loc0, dict):
                    continue
                phys = loc0.get("physicalLocation")
                if not isinstance(phys, dict):
                    continue
                art = phys.get("artifactLocation")
                if not isinstance(art, dict):
                    continue
                uri = art.get("uri")
                if not isinstance(uri, str) or not uri:
                    continue

                # P-17: check if in set
                norm_file = _extract_path_in_set(uri, set_root)
                if norm_file is None:
                    continue

                # P-18: lines
                start_line, end_line = _extract_lines(phys)

                # P-19: rule and classes
                raw_rule_id = res.get("ruleId")
                norm_rule_id = raw_rule_id if isinstance(raw_rule_id, str) else None
                rule = _find_rule(driver, norm_rule_id)
                classes = _result_classes(res, rule, tid)
                tokens = _message_tokens(res) if "vulnerable-dependency" in classes else set()

                tool_results[tid].append(
                    {
                        "rule_id": norm_rule_id,
                        "file": norm_file,
                        "start_line": start_line,
                        "end_line": end_line,
                        "classes": classes,
                        "tokens": tokens,
                    }
                )

    tools_out: dict[str, dict] = {}
    for tid in sorted(tool_results.keys()):
        in_set_results = tool_results[tid]
        matched_defect_ids: set[str] = set()
        fp_keys: set[tuple[str | None, str, int | None, int | None]] = set()

        for r in in_set_results:
            matched_any = False
            for d in defects:
                if _matches_defect(
                    r["file"],
                    r["classes"],
                    r["start_line"],
                    r["end_line"],
                    r["tokens"],
                    d,
                ):
                    matched_any = True
                    matched_defect_ids.add(d["id"])
            if not matched_any:
                fp_keys.add((r["rule_id"], r["file"], r["start_line"], r["end_line"]))

        tp = len(matched_defect_ids)
        fn = num_defects - tp
        fp = len(fp_keys)

        precision = round(tp / (tp + fp), 4) if (tp + fp) > 0 else None
        recall = round(tp / (tp + fn), 4) if num_defects > 0 else None
        f1 = round(2 * tp / (2 * tp + fp + fn), 4) if (2 * tp + fp + fn) > 0 else None

        tools_out[tid] = {
            "tp": tp,
            "fp": fp,
            "fn": fn,
            "precision": precision,
            "recall": recall,
            "f1": f1,
        }

    return {"set": set_root, "defects": num_defects, "tools": tools_out}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="per-tool confusion matrix of SARIF against labels (CI-SPEC.md P-23)")
    parser.add_argument("--labels", required=True, help="the labels file (P-14)")
    parser.add_argument("sarif", nargs="+", help="SARIF 2.1.0 files")
    args = parser.parse_args(argv)
    with open(args.labels, encoding="utf-8") as fh:
        labels = json.load(fh)
    documents = []
    for path in args.sarif:
        with open(path, encoding="utf-8") as fh:
            documents.append(json.load(fh))
    json.dump(confusion_matrix(labels, documents), sys.stdout, indent=2)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())

