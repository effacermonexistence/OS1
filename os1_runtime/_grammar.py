"""Grammar and reconstruction helpers for tables and partial orders."""

from __future__ import annotations

import ast
import re
import statistics
from datetime import datetime
from typing import Optional


def parse_choices(text):
    if "Options:" in text:
        text = text.split("Options:", 1)[1]
    pairs = re.findall(r"(?m)^\s*\(([A-Z])\)[ \t]*([^\n]+)", text)
    if not pairs or len(dict(pairs)) != len(pairs):
        raise ValueError("missing or duplicate choice")
    return {k: v.strip() for k, v in pairs}


class Table:
    def _reconstruct_bbeh_table(
        self, text: str
    ) -> tuple[list[str], list[dict[str, str]], list[str]]:
        dims = re.search(
            r"table with (\d+) rows \(including the header\) and (\d+) columns", text, flags=re.I
        )
        if not dims:
            raise ValueError("missing table dimensions")
        n_rows, n_cols = int(dims.group(1)), int(dims.group(2))
        if not (2 <= n_rows <= 4096 and 2 <= n_cols <= 256 and n_rows * n_cols <= 32768):
            raise ValueError("invalid table dimensions")
        trace = [f"rows_including_header={n_rows}", f"cols={n_cols}"]
        if "markdown format" in text:
            headers, grid = self._parse_markdown_grid(text, n_cols)
            trace.append("source=markdown")
            if "merged every two rows" in text:
                grid = self._unmerge_every_two_rows(grid, n_cols, n_rows - 1)
                trace.append("repair=unmerge_two_rows")
            if "rotated to the right i times" in text:
                grid = [self._rotate_left(row, (idx + 1) % n_cols) for idx, row in enumerate(grid)]
                trace.append("repair=row_rotate_left_by_1_indexed_row")
            if "i-th column were rotated down i times" in text:
                grid = self._unrotate_columns_up(grid, n_cols)
                trace.append("repair=column_rotate_up_by_0_indexed_col")
            if 'replaced some values with "ERROR"' in text:
                order = "column" if "column-order" in text else "row"
                grid = self._fill_error_values(grid, self._extract_respectively_values(text), order)
                trace.append(f"repair=fill_ERROR_{order}_order")
            return headers, self._rows_from_grid(headers, grid), trace
        if "row-major format" in text:
            tokens = self._extract_as_follows_tokens(text)
            trace.append("source=row_major")
            if "failed to save the null values" in text:
                grid_all = self._reconstruct_missing_nulls(
                    tokens, n_rows, n_cols, self._extract_null_locations(text), "row"
                )
                trace.append("repair=row_major_missing_nulls")
            elif "after saving each row" in text and "random values" in text:
                grid_all = self._parse_row_major_appended_noise(tokens, n_rows, n_cols)
                trace.append("repair=row_major_appended_noise")
            else:
                grid_all = self._chunks(tokens, n_cols, n_rows)
            headers = grid_all[0]
            return headers, self._rows_from_grid(headers, grid_all[1:]), trace
        if "column-major format" in text:
            tokens = self._extract_as_follows_tokens(text)
            trace.append("source=column_major")
            if "failed to save the null values" in text:
                grid_all = self._reconstruct_missing_nulls(
                    tokens, n_rows, n_cols, self._extract_null_locations(text), "column"
                )
                trace.append("repair=column_major_missing_nulls")
            elif "after saving each column" in text and "random values" in text:
                grid_all = self._parse_column_major_appended_noise(tokens, n_rows, n_cols)
                trace.append("repair=column_major_appended_noise")
            else:
                grid_all = self._parse_column_major(tokens, n_rows, n_cols)
            headers = grid_all[0]
            return headers, self._rows_from_grid(headers, grid_all[1:]), trace
        raise ValueError("unsupported buggy table serialization")

    def _parse_markdown_grid(self, text: str, n_cols: int) -> tuple[list[str], list[list[str]]]:
        before = text.split("However,", 1)[0]
        lines = [line.strip() for line in before.splitlines() if line.strip().startswith("|")]
        if len(lines) < 3:
            raise ValueError("markdown table lines missing")
        headers = [cell.strip() for cell in lines[0].strip("|").split("|")]
        if len(headers) != n_cols:
            raise ValueError("markdown header column count mismatch")
        grid: list[list[str]] = []
        for line in lines[2:]:
            cells = [
                cell.strip().strip(".").strip()
                for cell in line.strip().rstrip(".").strip().strip("|").split("|")
            ]
            if len(cells) != n_cols:
                raise ValueError("markdown row column count mismatch")
            grid.append(cells)
        return headers, grid

    def _extract_as_follows_tokens(self, text: str) -> list[str]:
        m = re.search(r"as follows:\s*\n\n\[(.*?)\]\.?\s*\n\nHowever", text, flags=re.S)
        if not m:
            raise ValueError("bracket table payload missing")
        return [tok.strip().strip('"').strip("'") for tok in m.group(1).split(",")]

    def _extract_respectively_values(self, text: str) -> list[str]:
        m = re.search(r"respectively as follows:\s*\[(.*?)\]", text, flags=re.S)
        if not m:
            raise ValueError("ERROR replacement list missing")
        return [tok.strip().strip('"').strip("'") for tok in m.group(1).split(",")]

    def _extract_null_locations(self, text: str) -> set[tuple[int, int]]:
        m = re.search(r"locations .*?:\s*(\[[^\]]+\])", text, flags=re.S)
        if not m:
            raise ValueError("null location list missing")
        try:
            value = ast.literal_eval(m.group(1))
        except Exception as exc:  # noqa: BLE001
            raise ValueError(f"null location parse failed: {exc}") from exc
        return {(int(r), int(c)) for r, c in value}

    def _chunks(self, tokens: list[str], n_cols: int, n_rows: int) -> list[list[str]]:
        need = n_cols * n_rows
        if len(tokens) < need:
            raise ValueError("not enough row-major tokens")
        return [tokens[i * n_cols : (i + 1) * n_cols] for i in range(n_rows)]

    def _parse_column_major(self, tokens: list[str], n_rows: int, n_cols: int) -> list[list[str]]:
        if len(tokens) != n_rows * n_cols:
            raise ValueError("not enough column-major tokens")
        cols = [tokens[i * n_rows : (i + 1) * n_rows] for i in range(n_cols)]
        return [[cols[c][r] for c in range(n_cols)] for r in range(n_rows)]

    def _parse_column_major_appended_noise(
        self, tokens: list[str], n_rows: int, n_cols: int
    ) -> list[list[str]]:
        cols: list[list[str]] = []
        pos = 0
        for c in range(n_cols):
            col = tokens[pos : pos + n_rows]
            if len(col) != n_rows:
                raise ValueError("column-major noise payload ended early")
            cols.append(col)
            pos += n_rows + c
        return [[cols[c][r] for c in range(n_cols)] for r in range(n_rows)]

    def _parse_row_major_appended_noise(
        self, tokens: list[str], n_rows: int, n_cols: int
    ) -> list[list[str]]:
        rows: list[list[str]] = []
        pos = 0
        for r in range(n_rows):
            row = tokens[pos : pos + n_cols]
            if len(row) != n_cols:
                raise ValueError("row-major noise payload ended early")
            rows.append(row)
            pos += n_cols + r
        return rows

    def _reconstruct_missing_nulls(
        self, tokens: list[str], n_rows: int, n_cols: int, nulls: set[tuple[int, int]], order: str
    ) -> list[list[str]]:
        grid: list[list[Optional[str]]] = [[None for _ in range(n_cols)] for _ in range(n_rows)]
        for r, c in nulls:
            if not (0 <= r < n_rows and 0 <= c < n_cols):
                raise ValueError("null location out of bounds")
            grid[r][c] = "null"
        idx = 0
        coords = (
            ((r, c) for r in range(n_rows) for c in range(n_cols))
            if order == "row"
            else ((r, c) for c in range(n_cols) for r in range(n_rows))
        )
        for r, c in coords:
            if grid[r][c] is None:
                if idx >= len(tokens):
                    raise ValueError("missing-null payload ended early")
                grid[r][c] = tokens[idx]
                idx += 1
        if idx != len(tokens):
            raise ValueError("unexpected table payload")
        return [[str(cell) for cell in row] for row in grid]

    def _rows_from_grid(self, headers: list[str], grid: list[list[str]]) -> list[dict[str, str]]:
        return [
            {headers[i].strip(): row[i].strip() for i in range(min(len(headers), len(row)))}
            for row in grid
        ]

    def _rotate_left(self, row: list[str], n: int) -> list[str]:
        n = n % len(row)
        return row[n:] + row[:n]

    def _unrotate_columns_up(self, grid: list[list[str]], n_cols: int) -> list[list[str]]:
        out = [row[:] for row in grid]
        n_rows = len(grid)
        for c in range(n_cols):
            col = [grid[r][c] for r in range(n_rows)]
            col = self._rotate_left(col, c % n_rows)
            for r, value in enumerate(col):
                out[r][c] = value
        return out

    def _unmerge_every_two_rows(
        self, grid: list[list[str]], n_cols: int, expected_rows: int
    ) -> list[list[str]]:
        out: list[list[str]] = []
        for row in grid:
            left: list[str] = []
            right: list[str] = []
            for cell in row:
                parts = [part.strip() for part in cell.split("&&", 1)]
                left.append(parts[0])
                right.append(parts[1] if len(parts) > 1 else "null")
            out.append(left)
            if len(out) < expected_rows:
                out.append(right)
        if len(out) < expected_rows:
            raise ValueError("merged table produced too few rows")
        return out[:expected_rows]

    def _fill_error_values(
        self, grid: list[list[str]], replacements: list[str], order: str
    ) -> list[list[str]]:
        out = [row[:] for row in grid]
        coords = [
            (r, c) for r in range(len(out)) for c in range(len(out[r])) if out[r][c] == "ERROR"
        ]
        if order == "column":
            coords.sort(key=lambda rc: (rc[1], rc[0]))
        if len(replacements) != len(coords):
            raise ValueError("not enough ERROR replacement values")
        for (r, c), value in zip(coords, replacements):
            out[r][c] = value
        return out

    def _answer_aggregate_query(
        self, text: str, headers: list[str], rows: list[dict[str, str]]
    ) -> tuple[str, list[str]]:
        qm = re.search(
            r"(?:Compute|Calculate) the absolute difference between the (mean|median|sum|stdev) of column ([A-Za-z0-9_]+) and column ([A-Za-z0-9_]+), only looking at the days where (.*?)\. Round the result to 2 decimal places",
            text,
            flags=re.S | re.I,
        )
        if not qm:
            raise ValueError("unsupported aggregate query shape")
        metric, col_a, col_b, cond_text = qm.groups()
        col_a = self._normalize_table_column(col_a)
        col_b = self._normalize_table_column(col_b)
        if col_a not in headers or col_b not in headers:
            raise ValueError("aggregate column not in table")
        conditions = [
            self._parse_condition(part.strip())
            for part in re.split(r"\s+and\s+", cond_text, flags=re.I)
        ]
        if any(c[0] not in headers for c in conditions):
            raise ValueError("missing condition column")
        selected = [
            row for row in rows if all(self._condition_holds(row, cond) for cond in conditions)
        ]
        values_a = [
            self._to_number(row.get(col_a))
            for row in selected
            if self._to_number(row.get(col_a)) is not None
        ]
        values_b = [
            self._to_number(row.get(col_b))
            for row in selected
            if self._to_number(row.get(col_b)) is not None
        ]
        agg_a = self._aggregate(metric.lower(), values_a)
        agg_b = self._aggregate(metric.lower(), values_b)
        result = abs(agg_a - agg_b)
        return f"{result:.2f}", [
            f"metric={metric.lower()}",
            f"cols={col_a},{col_b}",
            f"selected_rows={len(selected)}",
        ]

    def _parse_condition(self, text: str) -> tuple[str, str, str]:
        m = re.fullmatch(r"(.+?) (?:was|is) greater than ([0-9.]+)", text, flags=re.I)
        if m:
            return self._normalize_table_column(m.group(1)), ">", m.group(2)
        m = re.fullmatch(r"(.+?) (?:was|is) less than ([0-9.]+)", text, flags=re.I)
        if m:
            return self._normalize_table_column(m.group(1)), "<", m.group(2)
        m = re.fullmatch(r"the weekday is ([A-Za-z]+)", text, flags=re.I)
        if m:
            return "weekday", "=", m.group(1)
        m = re.match(r"the bed time was between ([0-9:]+) and ([0-9:]+)", text, flags=re.I)
        if m:
            return "bed_time", "between", f"{m.group(1)}|{m.group(2)}"
        raise ValueError(f"unsupported condition {text!r}")

    def _condition_holds(self, row: dict[str, str], cond: tuple[str, str, str]) -> bool:
        col, op, rhs = cond
        value = row.get(col)
        if op == "=":
            if col == "weekday" and (
                value is None or value.strip().lower() in {"null", "error", ""}
            ):
                value = self._weekday_from_date(row.get("date"))
                if value is None:
                    return False
            if value is None or value.strip().lower() in {"null", "error", ""}:
                return False
            if col == "weekday":
                return self._normalize_weekday(value) == self._normalize_weekday(rhs)
            return value.strip().lower() == rhs.lower()
        if value is None or value.strip().lower() in {"null", "error", ""}:
            return False
        if op == "between":
            lo, hi = rhs.split("|", 1)
            return lo <= value.strip() <= hi
        num = self._to_number(value)
        if num is None:
            return False
        target = float(rhs)
        return num > target if op == ">" else num < target

    def _normalize_table_column(self, text: str) -> str:
        t = text.strip().lower().replace("_", " ")
        t = re.sub(r"\b(the|column|number of|minutes|minute|ml|calories)\b", "", t)
        t = re.sub(r"\s+", " ", t).strip()
        mapping = {
            "calls": "num_calls",
            "emails": "num_emails",
            "messages": "num_messages",
            "meetings": "num_meetings",
            "tasks completed": "num_tasks_completed",
            "steps": "num_steps",
            "calories burned": "calories_burned",
            "burned": "calories_burned",
            "calories consumed": "calories_consumed",
            "consumed": "calories_consumed",
            "water intake": "water_intake_ml",
            "phone screen time": "phone_screen_time_minutes",
            "music listening": "music_listening_minutes",
            "coding": "coding_minutes",
            "study": "study_minutes",
            "exercise": "exercise_minutes",
            "sleep": "sleep_minutes",
            "weekday": "weekday",
            "bed time": "bed_time",
            "date": "date",
        }
        if t in mapping:
            return mapping[t]
        return t.replace(" ", "_")

    def _normalize_weekday(self, value: str) -> str:
        token = str(value).strip().lower()
        mapping = {
            "mon": "monday",
            "tue": "tuesday",
            "tues": "tuesday",
            "wed": "wednesday",
            "thu": "thursday",
            "thur": "thursday",
            "thurs": "thursday",
            "fri": "friday",
            "sat": "saturday",
            "sun": "sunday",
        }
        return mapping.get(token, token)

    def _weekday_from_date(self, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        raw = str(value).strip()
        if raw.lower() in {"null", "error", ""}:
            return None
        try:
            return datetime.strptime(raw, "%Y-%m-%d").strftime("%A")
        except ValueError:
            return None

    def _to_number(self, value: Optional[str]) -> Optional[float]:
        if value is None:
            return None
        s = str(value).strip()
        if s.lower() in {"null", "error", ""}:
            return None
        try:
            return float(s)
        except ValueError:
            return None

    def _aggregate(self, metric: str, values: list[float]) -> float:
        if not values:
            raise ValueError("no observations")
        if metric == "sum":
            return float(sum(values))
        if metric == "mean":
            return float(sum(values) / len(values))
        if metric == "median":
            return float(statistics.median(values))
        if metric == "stdev":
            return 0.0 if len(values) == 1 else float(statistics.stdev(values))
        raise ValueError(f"unsupported metric {metric}")


class Adjectives:
    family = "hyperbaton"
    executor_name = "adjective_order_partial_order_learner"

    OBJECT_NOUNS = {
        "fire extinguisher",
        "flower pot",
        "trash can",
        "car key",
        "sunglasses",
        "toolbox",
        "calculator",
        "screwdriver",
        "bicycle",
        "umbrella",
        "necklace",
        "earring",
        "speaker",
        "stapler",
        "camera",
        "wallet",
        "canvas",
        "hammer",
        "scissors",
        "bottle",
        "marker",
        "guitar",
        "pencil",
        "ruler",
        "chair",
        "table",
        "spoon",
        "brush",
        "plate",
        "house",
        "watch",
        "shirt",
        "plier",
        "knife",
        "clock",
        "candle",
        "banana",
        "wrench",
        "piano",
        "bowl",
        "fork",
        "bird",
        "sofa",
        "apple",
        "drill",
        "lamp",
        "ring",
        "vase",
        "book",
        "shoe",
        "ball",
        "door",
        "box",
        "pen",
        "dog",
        "bed",
        "bag",
        "jar",
        "cup",
        "car",
        "key",
        "hat",
        "saw",
    }

    ADJECTIVE_CATEGORIES = {
        **{
            word: "opinion"
            for word in "nice wonderful awful terrible good lovely repulsive ridiculous obnoxious silly mysterious".split()
        },
        **{word: "age" for word in "new brand-new ancient archaic old old-fashioned".split()},
        **{
            word: "size"
            for word in "tiny little small midsize medium-size normal-size big large huge enormous massive".split()
        },
        **{
            word: "shape"
            for word in "square circular triangular rectangular spherical pyramidal prismlike".split()
        },
        **{
            word: "color"
            for word in "red brown maroon violet aqua teal yellow black pink gray grey white green blue crimson cyan magenta indigo".split()
        },
        **{
            word: "origin"
            for word in "american mexican indian ethiopian nigerian congolese chinese brazilian filipino japanese thai turkish pakistani indonesian egyptian iranian russian bangladeshi german vietnamese".split()
        },
        **{
            word: "material"
            for word in "wool rubber leather glass paper plastic steel cardboard fiberglass iron cloth wood".split()
        },
        **{
            word: "purpose"
            for word in "drinking driving typing hiking eating whittling exercise walking smoking snorkeling".split()
        },
    }

    def _split_examples_and_options(self, text: str) -> tuple[str, dict[str, str]]:
        m = re.search(
            r"following sentences have correct adjective order:\s*(.+?)\n\s*In this variant of English,",
            text,
            flags=re.I | re.S,
        )
        if not m:
            raise ValueError("hyperbaton examples segment not parsed")
        options = parse_choices(text)
        if not options:
            raise ValueError("hyperbaton options not parsed")
        return m.group(1), options

    def _parse_example_phrases(self, examples_segment: str) -> list[str]:
        phrases = [
            phrase.strip()
            for phrase in re.findall(
                r"\(\d+\)\s*(.*?)(?=\s*\(\d+\)\s*|\Z)", examples_segment, flags=re.S
            )
            if phrase.strip()
        ]
        return [re.sub(r"\s+", " ", phrase).strip() for phrase in phrases]

    def _learn_order_graph(self, phrases: list[str]) -> tuple[dict[str, set[str]], int]:
        graph: dict[str, set[str]] = {}
        units_seen: set[str] = set()
        for phrase in phrases:
            units = self._order_units_before_object(phrase)
            if len(units) > 64 or len(graph) > 256:
                raise ValueError("large graph")
            units_seen.update(units)
            for i, before in enumerate(units):
                graph.setdefault(before, set())
                for after in units[i + 1 :]:
                    if before != after:
                        graph.setdefault(before, set()).add(after)
                        graph.setdefault(after, set())
        return graph, len(units_seen)

    def _transitive_closure(self, graph: dict[str, set[str]]) -> dict[str, set[str]]:
        closure = {node: set(edges) for node, edges in graph.items()}
        changed = True
        while changed:
            changed = False
            for node in list(closure):
                expanded = set(closure[node])
                for child in list(closure[node]):
                    expanded |= closure.get(child, set())
                if expanded != closure[node]:
                    closure[node] = expanded
                    changed = True
        return closure

    def _adjectives_before_object(self, phrase: str) -> list[str]:
        normalized = re.sub(r"[^A-Za-z\-\s]", " ", phrase.lower())
        normalized = re.sub(r"\s+", " ", normalized).strip()
        if not normalized:
            raise ValueError("empty hyperbaton phrase")
        for obj in sorted(self.OBJECT_NOUNS, key=lambda x: (-len(x.split()), -len(x))):
            if normalized == obj:
                return []
            suffix = " " + obj
            if normalized.endswith(suffix):
                prefix = normalized[: -len(suffix)].strip()
                return prefix.split() if prefix else []
        parts = normalized.split()
        if len(parts) < 2:
            return []
        return parts[:-1]

    def _order_units_before_object(self, phrase: str) -> list[str]:
        units: list[str] = []
        for adjective in self._adjectives_before_object(phrase):
            units.append(self.ADJECTIVE_CATEGORIES.get(adjective, adjective))
        compressed: list[str] = []
        for unit in units:
            if not compressed or compressed[-1] != unit:
                compressed.append(unit)
        return compressed

    def _option_verdict(self, adjectives: list[str], closure: dict[str, set[str]]) -> str:
        if len(adjectives) < 2:
            return "valid"
        unknown = False
        for i, before in enumerate(adjectives):
            for after in adjectives[i + 1 :]:
                if before == after:
                    continue
                if before in closure.get(after, set()):
                    return "invalid"
                if after not in closure.get(before, set()):
                    unknown = True
        return "unknown" if unknown else "valid"
