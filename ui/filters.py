"""Query filters for the explore page."""


def _like_text(text):
    """`text` as a literal inside an ILIKE pattern: % and _ match only themselves."""
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def facility_filter(
    state=None,
    district=None,
    types=(),
    ownerships=(),
    sources=(),
    name="",
    multi_source=False,
):
    """A WHERE clause over v_facility and its parameters, for the filters chosen.

    Every value travels as a parameter, never as text in the query, so nothing a
    visitor types can change the query.
    """
    clauses, params = [], []
    if state:
        clauses.append("state = ?")
        params.append(state)
    if district:
        clauses.append("district = ?")
        params.append(district)
    for column, values in (("facility_type", types), ("ownership", ownerships)):
        if values:
            clauses.append(f"{column} IN ({', '.join('?' * len(values))})")
            params.extend(values)
    if sources:
        clauses.append("list_has_any(string_split(sources, ','), ?)")
        params.append(list(sources))
    if name and name.strip():
        clauses.append("name ILIKE ? ESCAPE '\\'")
        params.append(f"%{_like_text(name.strip())}%")
    if multi_source:
        clauses.append("n_sources > 1")
    return (" AND ".join(clauses) or "TRUE"), params
