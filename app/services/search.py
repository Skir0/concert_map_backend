from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


class SearchService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def search(
        self, *, q=None, type=None, city=None, date_from=None, date_to=None,
        artist=None, place=None, author_id=None, sort="relevance", order="desc",
        limit=20, offset=0,
    ):
        # Only allowlisted SQL identifiers are interpolated; all input values are bound.
        sort_column = {"relevance": "relevance", "date": "date", "title": "title"}[sort]
        direction = {"asc": "ASC", "desc": "DESC"}[order]
        parameters = {"q": q, "limit": limit, "offset": offset}
        branches = []
        for kind, alias in (("event", "e"), ("news", "n")):
            if type is not None and type != kind:
                continue
            if kind == "event" and author_id is not None:
                continue
            date_column = "e.starts_at" if kind == "event" else "n.published_at"
            conditions = []
            if q:
                conditions.append(f"{alias}.search_vector @@ query.value")
            for name, value, expression in (
                ("city", city, "lower(e.city) = lower(:city)"),
                ("artist", artist, "strpos(lower(e.artist_name), lower(:artist)) > 0"),
                ("place", place, "strpos(lower(e.place_name), lower(:place)) > 0"),
                ("date_from", date_from, f"{date_column} >= :date_from"),
                ("date_to", date_to, f"{date_column} <= :date_to"),
                ("author_id", author_id, "n.event_admin_id = :author_id"),
            ):
                if value is not None:
                    conditions.append(expression)
                    parameters[name] = value
            rank = f"ts_rank({alias}.search_vector, query.value)" if q else "0::real"
            if kind == "event":
                fields = "e.starts_at AS date, e.id AS event_id, NULL::integer AS author_id, e.event_url AS url"
                source = "events e"
            else:
                fields = "n.published_at AS date, n.event_id, n.event_admin_id AS author_id, n.url"
                source = "news n LEFT JOIN events e ON e.id = n.event_id"
            branches.append(f"""
                SELECT '{kind}'::text AS type, {alias}.id, {alias}.title,
                       {fields}, e.city, e.artist_name, e.place_name,
                       {rank} AS relevance
                FROM {source} CROSS JOIN query
                WHERE {' AND '.join(conditions) or 'true'}
            """)
        if not branches:
            return {"items": [], "total": 0, "limit": limit, "offset": offset}
        # Count and page share one database snapshot, including pages beyond the end.
        statement = text(f"""
            WITH query AS (SELECT plainto_tsquery('russian', :q) AS value),
            matches AS ({' UNION ALL '.join(branches)}),
            page AS (
                SELECT * FROM matches
                ORDER BY {sort_column} {direction} NULLS LAST, type, id
                LIMIT :limit OFFSET :offset
            )
            SELECT page.*, totals.total
            FROM (SELECT count(*) AS total FROM matches) totals
            LEFT JOIN page ON true
            ORDER BY page.{sort_column} {direction} NULLS LAST, page.type, page.id
        """)
        rows = (await self.db.execute(statement, parameters)).mappings().all()
        return {
            "items": [
                {key: value for key, value in row.items() if key != "total"}
                for row in rows if row["id"] is not None
            ],
            "total": rows[0]["total"], "limit": limit, "offset": offset,
        }
