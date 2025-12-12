import os
from typing import Any, Optional

import pandas as pd
import streamlit as st
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from dotenv import load_dotenv


# -----------------------------
# Page config
# -----------------------------
st.set_page_config(
    page_title="Music Library DB (CRUD + Queries)",
    page_icon="🎵",
    layout="wide",
)
load_dotenv()


# -----------------------------
# Connection / Engine
# -----------------------------
def build_engine() -> Engine:
    database_url = os.getenv("DATABASE_URL")
    if database_url:
        return create_engine(database_url, pool_pre_ping=True)

    pghost = os.getenv("PGHOST", "localhost")
    pgport = os.getenv("PGPORT", "5432")
    pgdatabase = os.getenv("PGDATABASE")
    pguser = os.getenv("PGUSER")
    pgpassword = os.getenv("PGPASSWORD")
    pgsslmode = os.getenv("PGSSLMODE", "require")

    if not all([pgdatabase, pguser, pgpassword]):
        st.error(
            "Missing DB credentials. Set PGDATABASE, PGUSER, PGPASSWORD (and usually PGHOST) in your .env "
            "or provide DATABASE_URL."
        )
        st.stop()

    db_url = (
        f"postgresql+psycopg2://{pguser}:{pgpassword}@{pghost}:{pgport}/{pgdatabase}"
        f"?sslmode={pgsslmode}"
    )
    return create_engine(db_url, pool_pre_ping=True)


engine = build_engine()


# -----------------------------
# Helpers
# -----------------------------
def fetch_df(sql: str, params: Optional[dict[str, Any]] = None) -> pd.DataFrame:
    try:
        with engine.connect() as conn:
            return pd.read_sql(text(sql), conn, params=params or {})
    except Exception as e:
        st.error(f"Query failed:\n{e}")
        return pd.DataFrame()


def exec_returning_one(sql: str, params: dict[str, Any]) -> Optional[dict[str, Any]]:
    try:
        with engine.begin() as conn:
            df = pd.read_sql(text(sql), conn, params=params)
        if df.empty:
            return None
        return df.iloc[0].to_dict()
    except Exception as e:
        st.error(f"Write failed:\n{e}")
        return None


def flash(key: str, label: str, rec: dict[str, Any], fields: list[str]):
    shown = ", ".join([f"{f}={rec.get(f)}" for f in fields])
    st.success(f"{label}: {shown}")
    st.session_state[key] = None


# Session flash keys
st.session_state.setdefault("just_inserted", None)
st.session_state.setdefault("just_updated", None)
st.session_state.setdefault("just_deleted", None)


# -----------------------------
# Landing / Description
# -----------------------------
st.title("🎵 Music Library Database App")
st.caption("Streamlit + PostgreSQL (Neon) — CRUD + advanced SQL queries")

with st.expander(
    "About this database (for your required landing page write-up)", expanded=True
):
    st.markdown(
        """
**Database description:**  
This database stores users, instruments, songs, sheet music files, recordings, and user interactions
(favorites/ratings/access dates). It is normalized using separate entity tables (Users, Instruments, Songs)
and relationship tables (UserInstruments, SheetMusic, UserSheetInteractions).

**Navigation:**  
- Use the **CRUD tabs** to create, view, update, and delete records for core tables.
- Use **User Interactions (CRUD)** to insert ratings/favorites and see analytics update immediately.
- Use **Advanced Queries** to view multi-table joins, aggregations, and window-function analytics.

**Advanced queries included in this app:**  
1) Multi-table **JOIN**: “Sheet Library” combining SheetMusic + Songs + Instruments  
2) **Aggregation (GROUP BY)**: average rating and favorite counts per song  
3) **Window function**: rank songs within each genre by average rating
        """
    )


# -----------------------------
# Sidebar options
# -----------------------------
with st.sidebar:
    st.header("Options")
    row_limit = st.number_input(
        "Row limit", min_value=1, max_value=5000, value=250, step=50
    )
    show_sql_help = st.checkbox("Show SQL snippets (for documentation)", value=False)


# -----------------------------
# Common fetchers
# -----------------------------
def fetch_users() -> pd.DataFrame:
    return fetch_df(
        """
        SELECT user_id, name, email, join_date
        FROM users
        ORDER BY user_id
        """
    )


def fetch_songs() -> pd.DataFrame:
    return fetch_df(
        """
        SELECT song_id, title, composer, genre, year_composed
        FROM songs
        ORDER BY song_id
        """
    )


def fetch_instruments() -> pd.DataFrame:
    return fetch_df(
        """
        SELECT instrument_id, instrument_name, concert_key, family
        FROM instruments
        ORDER BY instrument_id
        """
    )


def fetch_sheetmusic(lim: int) -> pd.DataFrame:
    return fetch_df(
        """
        SELECT sheet_id, song_id, instrument_id, difficulty_level, file_location
        FROM sheetmusic
        ORDER BY sheet_id
        LIMIT :lim
        """,
        {"lim": int(lim)},
    )


def fetch_interactions(lim: int) -> pd.DataFrame:
    return fetch_df(
        """
        SELECT interaction_id, user_id, sheet_id, date_accessed, favorite, rating
        FROM usersheetinteractions
        ORDER BY interaction_id DESC
        LIMIT :lim
        """,
        {"lim": int(lim)},
    )


def fetch_interactions_joined(lim: int) -> pd.DataFrame:
    # Nice display: user + song + instrument + difficulty + rating/favorite
    return fetch_df(
        """
        SELECT
            usi.interaction_id,
            u.user_id,
            u.name AS user_name,
            usi.date_accessed,
            usi.favorite,
            usi.rating,
            sm.sheet_id,
            s.title AS song_title,
            i.instrument_name,
            sm.difficulty_level
        FROM usersheetinteractions usi
        JOIN users u ON u.user_id = usi.user_id
        JOIN sheetmusic sm ON sm.sheet_id = usi.sheet_id
        JOIN songs s ON s.song_id = sm.song_id
        JOIN instruments i ON i.instrument_id = sm.instrument_id
        ORDER BY usi.interaction_id DESC
        LIMIT :lim
        """,
        {"lim": int(lim)},
    )


# -----------------------------
# CRUD: Songs
# -----------------------------
def insert_song(
    title: str, composer: Optional[str], genre: Optional[str], year: Optional[int]
):
    return exec_returning_one(
        """
        INSERT INTO songs (title, composer, genre, year_composed)
        VALUES (:t, :c, :g, :y)
        RETURNING song_id, title, composer, genre, year_composed
        """,
        {"t": title, "c": composer, "g": genre, "y": year},
    )


def update_song(
    song_id: int,
    title: str,
    composer: Optional[str],
    genre: Optional[str],
    year: Optional[int],
):
    return exec_returning_one(
        """
        UPDATE songs
        SET title = :t, composer = :c, genre = :g, year_composed = :y
        WHERE song_id = :sid
        RETURNING song_id, title, composer, genre, year_composed
        """,
        {"sid": int(song_id), "t": title, "c": composer, "g": genre, "y": year},
    )


def delete_song(song_id: int):
    return exec_returning_one(
        """
        DELETE FROM songs
        WHERE song_id = :sid
        RETURNING song_id, title, composer, genre, year_composed
        """,
        {"sid": int(song_id)},
    )


# -----------------------------
# CRUD: Instruments
# -----------------------------
def insert_instrument(name: str, concert_key: Optional[str], family: Optional[str]):
    return exec_returning_one(
        """
        INSERT INTO instruments (instrument_name, concert_key, family)
        VALUES (:n, :k, :f)
        RETURNING instrument_id, instrument_name, concert_key, family
        """,
        {"n": name, "k": concert_key, "f": family},
    )


def update_instrument(
    instrument_id: int, name: str, concert_key: Optional[str], family: Optional[str]
):
    return exec_returning_one(
        """
        UPDATE instruments
        SET instrument_name = :n, concert_key = :k, family = :f
        WHERE instrument_id = :iid
        RETURNING instrument_id, instrument_name, concert_key, family
        """,
        {"iid": int(instrument_id), "n": name, "k": concert_key, "f": family},
    )


def delete_instrument(instrument_id: int):
    return exec_returning_one(
        """
        DELETE FROM instruments
        WHERE instrument_id = :iid
        RETURNING instrument_id, instrument_name, concert_key, family
        """,
        {"iid": int(instrument_id)},
    )


# -----------------------------
# CRUD: SheetMusic
# -----------------------------
def insert_sheetmusic(
    song_id: int, instrument_id: int, difficulty: Optional[str], file_location: str
):
    return exec_returning_one(
        """
        INSERT INTO sheetmusic (song_id, instrument_id, difficulty_level, file_location)
        VALUES (:sid, :iid, :d, :loc)
        RETURNING sheet_id, song_id, instrument_id, difficulty_level, file_location
        """,
        {
            "sid": int(song_id),
            "iid": int(instrument_id),
            "d": difficulty,
            "loc": file_location,
        },
    )


def update_sheetmusic(
    sheet_id: int,
    song_id: int,
    instrument_id: int,
    difficulty: Optional[str],
    file_location: str,
):
    return exec_returning_one(
        """
        UPDATE sheetmusic
        SET song_id = :sid, instrument_id = :iid, difficulty_level = :d, file_location = :loc
        WHERE sheet_id = :shid
        RETURNING sheet_id, song_id, instrument_id, difficulty_level, file_location
        """,
        {
            "shid": int(sheet_id),
            "sid": int(song_id),
            "iid": int(instrument_id),
            "d": difficulty,
            "loc": file_location,
        },
    )


def delete_sheetmusic(sheet_id: int):
    return exec_returning_one(
        """
        DELETE FROM sheetmusic
        WHERE sheet_id = :shid
        RETURNING sheet_id, song_id, instrument_id, difficulty_level, file_location
        """,
        {"shid": int(sheet_id)},
    )


# -----------------------------
# CRUD: UserSheetInteractions
# -----------------------------
def insert_interaction(
    user_id: int,
    sheet_id: int,
    date_accessed: Optional[str],
    favorite: bool,
    rating: Optional[int],
):
    return exec_returning_one(
        """
        INSERT INTO usersheetinteractions (user_id, sheet_id, date_accessed, favorite, rating)
        VALUES (:uid, :sid, :dt, :fav, :r)
        RETURNING interaction_id, user_id, sheet_id, date_accessed, favorite, rating
        """,
        {
            "uid": int(user_id),
            "sid": int(sheet_id),
            "dt": date_accessed,
            "fav": bool(favorite),
            "r": rating,
        },
    )


def update_interaction(
    interaction_id: int,
    user_id: int,
    sheet_id: int,
    date_accessed: Optional[str],
    favorite: bool,
    rating: Optional[int],
):
    return exec_returning_one(
        """
        UPDATE usersheetinteractions
        SET user_id = :uid, sheet_id = :sid, date_accessed = :dt, favorite = :fav, rating = :r
        WHERE interaction_id = :iid
        RETURNING interaction_id, user_id, sheet_id, date_accessed, favorite, rating
        """,
        {
            "iid": int(interaction_id),
            "uid": int(user_id),
            "sid": int(sheet_id),
            "dt": date_accessed,
            "fav": bool(favorite),
            "r": rating,
        },
    )


def delete_interaction(interaction_id: int):
    return exec_returning_one(
        """
        DELETE FROM usersheetinteractions
        WHERE interaction_id = :iid
        RETURNING interaction_id, user_id, sheet_id, date_accessed, favorite, rating
        """,
        {"iid": int(interaction_id)},
    )


# -----------------------------
# Advanced Queries
# -----------------------------
def q_sheet_library(lim: int) -> pd.DataFrame:
    return fetch_df(
        """
        SELECT
            sm.sheet_id,
            s.title AS song_title,
            s.composer,
            s.genre,
            i.instrument_name,
            i.concert_key,
            i.family,
            sm.difficulty_level,
            sm.file_location
        FROM sheetmusic sm
        JOIN songs s ON s.song_id = sm.song_id
        JOIN instruments i ON i.instrument_id = sm.instrument_id
        ORDER BY sm.sheet_id
        LIMIT :lim
        """,
        {"lim": int(lim)},
    )


def q_song_ratings_agg(lim: int) -> pd.DataFrame:
    return fetch_df(
        """
        SELECT
            s.song_id,
            s.title,
            s.genre,
            COUNT(usi.interaction_id) AS num_interactions,
            AVG(usi.rating) AS avg_rating,
            SUM(CASE WHEN usi.favorite THEN 1 ELSE 0 END) AS favorites
        FROM songs s
        LEFT JOIN sheetmusic sm ON sm.song_id = s.song_id
        LEFT JOIN usersheetinteractions usi ON usi.sheet_id = sm.sheet_id
        GROUP BY s.song_id, s.title, s.genre
        ORDER BY avg_rating DESC NULLS LAST, favorites DESC, num_interactions DESC
        LIMIT :lim
        """,
        {"lim": int(lim)},
    )


def q_genre_rank_window(lim: int) -> pd.DataFrame:
    return fetch_df(
        """
        WITH song_stats AS (
            SELECT
                s.song_id,
                s.title,
                s.genre,
                AVG(usi.rating) AS avg_rating,
                COUNT(usi.interaction_id) AS num_interactions
            FROM songs s
            LEFT JOIN sheetmusic sm ON sm.song_id = s.song_id
            LEFT JOIN usersheetinteractions usi ON usi.sheet_id = sm.sheet_id
            GROUP BY s.song_id, s.title, s.genre
        )
        SELECT
            genre,
            song_id,
            title,
            avg_rating,
            num_interactions,
            DENSE_RANK() OVER (
                PARTITION BY genre
                ORDER BY avg_rating DESC NULLS LAST, num_interactions DESC
            ) AS genre_rank
        FROM song_stats
        ORDER BY genre, genre_rank, title
        LIMIT :lim
        """,
        {"lim": int(lim)},
    )


# -----------------------------
# Tabs
# -----------------------------
tab_overview, tab_songs, tab_instruments, tab_sheet, tab_interactions, tab_queries = (
    st.tabs(
        [
            "🏠 Overview",
            "🎼 Songs (CRUD)",
            "🎺 Instruments (CRUD)",
            "📄 Sheet Music (CRUD)",
            "⭐ Interactions (CRUD)",
            "📊 Advanced Queries",
        ]
    )
)

with tab_overview:
    c1, c2 = st.columns(2)

    with c1:
        st.subheader("Quick counts")
        counts = fetch_df(
            """
            SELECT 'songs' AS table_name, COUNT(*) AS n FROM songs
            UNION ALL SELECT 'instruments', COUNT(*) FROM instruments
            UNION ALL SELECT 'sheetmusic', COUNT(*) FROM sheetmusic
            UNION ALL SELECT 'users', COUNT(*) FROM users
            UNION ALL SELECT 'usersheetinteractions', COUNT(*) FROM usersheetinteractions
            ORDER BY table_name
            """
        )
        st.dataframe(counts, use_container_width=True, hide_index=True)

    with c2:
        st.subheader("Recent interactions (joined preview)")
        st.dataframe(
            fetch_interactions_joined(int(min(row_limit, 50))), use_container_width=True
        )

    if show_sql_help:
        st.code("See app.py for SQL used in counts + preview.", language="sql")


# -----------------------------
# Songs CRUD tab
# -----------------------------
with tab_songs:
    st.subheader("Songs")

    if st.session_state.get("just_inserted"):
        flash(
            "just_inserted",
            "✅ Inserted song",
            st.session_state["just_inserted"],
            ["song_id", "title"],
        )
    if st.session_state.get("just_updated"):
        flash(
            "just_updated",
            "✏️ Updated song",
            st.session_state["just_updated"],
            ["song_id", "title"],
        )
    if st.session_state.get("just_deleted"):
        flash(
            "just_deleted",
            "🗑️ Deleted song",
            st.session_state["just_deleted"],
            ["song_id", "title"],
        )

    songs = fetch_songs()
    st.dataframe(songs.head(int(row_limit)), use_container_width=True)

    st.markdown("### ➕ Insert")
    with st.form("song_insert", clear_on_submit=False):
        a, b = st.columns(2)
        with a:
            title = st.text_input("Title*", placeholder="Moonlight Sonata")
            composer = st.text_input("Composer (optional)", placeholder="Beethoven")
        with b:
            genre = st.text_input("Genre (optional)", placeholder="Classical")
            year = st.number_input(
                "Year composed (optional)",
                min_value=0,
                max_value=3000,
                value=1800,
                step=1,
            )
            year_null = st.checkbox("Set year to NULL", value=False)
        if st.form_submit_button("Insert song"):
            if not title.strip():
                st.warning("Title is required.")
            else:
                rec = insert_song(
                    title.strip(),
                    composer.strip() or None,
                    genre.strip() or None,
                    None if year_null else int(year),
                )
                if rec:
                    st.session_state.just_inserted = rec
                    st.rerun()

    st.markdown("### ✏️ Update")
    if songs.empty:
        st.caption("No songs to update.")
    else:
        choices = {
            int(r.song_id): f"{int(r.song_id)} — {r.title}" for _, r in songs.iterrows()
        }
        sid = st.selectbox(
            "Song",
            options=list(choices.keys()),
            format_func=lambda k: choices[k],
            key="song_upd_sel",
        )
        current = songs[songs["song_id"] == sid].iloc[0]

        with st.form("song_update", clear_on_submit=False):
            a, b = st.columns(2)
            with a:
                new_title = st.text_input("Title*", value=str(current["title"]))
                new_composer = st.text_input(
                    "Composer", value=str(current["composer"] or "")
                )
            with b:
                new_genre = st.text_input("Genre", value=str(current["genre"] or ""))
                cur_year = current["year_composed"]
                new_year = st.number_input(
                    "Year composed",
                    min_value=0,
                    max_value=3000,
                    value=int(cur_year or 0),
                    step=1,
                )
                year_is_null = st.checkbox("Set year to NULL", value=cur_year is None)
            if st.form_submit_button("Update song"):
                if not new_title.strip():
                    st.warning("Title is required.")
                else:
                    rec = update_song(
                        int(sid),
                        new_title.strip(),
                        new_composer.strip() or None,
                        new_genre.strip() or None,
                        None if year_is_null else int(new_year),
                    )
                    if rec:
                        st.session_state.just_updated = rec
                        st.rerun()

    st.markdown("### 🗑️ Delete")
    if songs.empty:
        st.caption("No songs to delete.")
    else:
        del_sid = st.selectbox(
            "Select song",
            options=list(choices.keys()),
            format_func=lambda k: choices[k],
            key="song_del_sel",
        )
        confirm = st.checkbox("Confirm deletion", key="song_del_confirm")
        st.caption(
            "Note: Songs may be referenced by SheetMusic and Recordings. Cascades exist for some relationships."
        )
        if st.button("Delete selected song"):
            if not confirm:
                st.warning("Please confirm before deleting.")
            else:
                rec = delete_song(int(del_sid))
                if rec:
                    st.session_state.just_deleted = rec
                    st.rerun()


# -----------------------------
# Instruments CRUD tab
# -----------------------------
with tab_instruments:
    st.subheader("Instruments")

    if st.session_state.get("just_inserted"):
        flash(
            "just_inserted",
            "✅ Inserted instrument",
            st.session_state["just_inserted"],
            ["instrument_id", "instrument_name"],
        )
    if st.session_state.get("just_updated"):
        flash(
            "just_updated",
            "✏️ Updated instrument",
            st.session_state["just_updated"],
            ["instrument_id", "instrument_name"],
        )
    if st.session_state.get("just_deleted"):
        flash(
            "just_deleted",
            "🗑️ Deleted instrument",
            st.session_state["just_deleted"],
            ["instrument_id", "instrument_name"],
        )

    inst = fetch_instruments()
    st.dataframe(inst.head(int(row_limit)), use_container_width=True)

    st.markdown("### ➕ Insert")
    with st.form("inst_insert", clear_on_submit=False):
        a, b = st.columns(2)
        with a:
            name = st.text_input("Instrument name*", placeholder="Clarinet")
            key = st.text_input("Concert key (optional)", placeholder="Bb")
        with b:
            family = st.text_input("Family (optional)", placeholder="Woodwind")
        if st.form_submit_button("Insert instrument"):
            if not name.strip():
                st.warning("Instrument name is required.")
            else:
                rec = insert_instrument(
                    name.strip(), key.strip() or None, family.strip() or None
                )
                if rec:
                    st.session_state.just_inserted = rec
                    st.rerun()

    st.markdown("### ✏️ Update")
    if inst.empty:
        st.caption("No instruments to update.")
    else:
        inst_choices = {
            int(r.instrument_id): f"{int(r.instrument_id)} — {r.instrument_name}"
            for _, r in inst.iterrows()
        }
        iid = st.selectbox(
            "Instrument",
            options=list(inst_choices.keys()),
            format_func=lambda k: inst_choices[k],
            key="inst_upd_sel",
        )
        cur = inst[inst["instrument_id"] == iid].iloc[0]

        with st.form("inst_update", clear_on_submit=False):
            a, b = st.columns(2)
            with a:
                new_name = st.text_input(
                    "Instrument name*", value=str(cur["instrument_name"] or "")
                )
                new_key = st.text_input(
                    "Concert key", value=str(cur["concert_key"] or "")
                )
            with b:
                new_family = st.text_input("Family", value=str(cur["family"] or ""))
            if st.form_submit_button("Update instrument"):
                if not new_name.strip():
                    st.warning("Instrument name is required.")
                else:
                    rec = update_instrument(
                        int(iid),
                        new_name.strip(),
                        new_key.strip() or None,
                        new_family.strip() or None,
                    )
                    if rec:
                        st.session_state.just_updated = rec
                        st.rerun()

    st.markdown("### 🗑️ Delete")
    if inst.empty:
        st.caption("No instruments to delete.")
    else:
        del_iid = st.selectbox(
            "Select instrument",
            options=list(inst_choices.keys()),
            format_func=lambda k: inst_choices[k],
            key="inst_del_sel",
        )
        confirm = st.checkbox("Confirm deletion", key="inst_del_confirm")
        st.caption(
            "Note: Instruments referenced by SheetMusic/UserInstruments may block deletes unless cascaded."
        )
        if st.button("Delete selected instrument"):
            if not confirm:
                st.warning("Please confirm before deleting.")
            else:
                rec = delete_instrument(int(del_iid))
                if rec:
                    st.session_state.just_deleted = rec
                    st.rerun()


# -----------------------------
# SheetMusic CRUD tab
# -----------------------------
with tab_sheet:
    st.subheader("Sheet Music")

    if st.session_state.get("just_inserted"):
        flash(
            "just_inserted",
            "✅ Inserted sheet music",
            st.session_state["just_inserted"],
            ["sheet_id", "song_id", "instrument_id"],
        )
    if st.session_state.get("just_updated"):
        flash(
            "just_updated",
            "✏️ Updated sheet music",
            st.session_state["just_updated"],
            ["sheet_id", "song_id", "instrument_id"],
        )
    if st.session_state.get("just_deleted"):
        flash(
            "just_deleted",
            "🗑️ Deleted sheet music",
            st.session_state["just_deleted"],
            ["sheet_id", "song_id", "instrument_id"],
        )

    songs = fetch_songs()
    inst = fetch_instruments()
    sheet = fetch_sheetmusic(int(row_limit))
    st.dataframe(sheet, use_container_width=True)

    song_label = {
        int(r.song_id): f"{int(r.song_id)} — {r.title}" for _, r in songs.iterrows()
    }
    inst_label = {
        int(r.instrument_id): f"{int(r.instrument_id)} — {r.instrument_name}"
        for _, r in inst.iterrows()
    }

    st.markdown("### ➕ Insert")
    with st.form("sheet_insert", clear_on_submit=False):
        a, b = st.columns(2)
        with a:
            sid = st.selectbox(
                "Song*",
                options=list(song_label.keys()),
                format_func=lambda k: song_label[k],
            )
            iid = st.selectbox(
                "Instrument*",
                options=list(inst_label.keys()),
                format_func=lambda k: inst_label[k],
            )
        with b:
            difficulty = st.text_input(
                "Difficulty (optional)",
                placeholder="Beginner / Intermediate / Advanced",
            )
            file_loc = st.text_input(
                "File location*", placeholder="/files/sheet/example.pdf"
            )
        if st.form_submit_button("Insert sheet music"):
            if not file_loc.strip():
                st.warning("File location is required.")
            else:
                rec = insert_sheetmusic(
                    int(sid), int(iid), difficulty.strip() or None, file_loc.strip()
                )
                if rec:
                    st.session_state.just_inserted = rec
                    st.rerun()

    st.markdown("### ✏️ Update")
    if sheet.empty:
        st.caption("No sheet music to update.")
    else:
        sheet_choices = {
            int(
                r.sheet_id
            ): f"{int(r.sheet_id)} — song {int(r.song_id)} / instr {int(r.instrument_id)}"
            for _, r in sheet.iterrows()
        }
        shid = st.selectbox(
            "Sheet",
            options=list(sheet_choices.keys()),
            format_func=lambda k: sheet_choices[k],
            key="sheet_upd_sel",
        )
        cur = sheet[sheet["sheet_id"] == shid].iloc[0]

        with st.form("sheet_update", clear_on_submit=False):
            a, b = st.columns(2)
            with a:
                new_sid = st.selectbox(
                    "Song*",
                    options=list(song_label.keys()),
                    index=list(song_label.keys()).index(int(cur["song_id"])),
                    format_func=lambda k: song_label[k],
                )
                new_iid = st.selectbox(
                    "Instrument*",
                    options=list(inst_label.keys()),
                    index=list(inst_label.keys()).index(int(cur["instrument_id"])),
                    format_func=lambda k: inst_label[k],
                )
            with b:
                new_diff = st.text_input(
                    "Difficulty", value=str(cur["difficulty_level"] or "")
                )
                new_loc = st.text_input(
                    "File location*", value=str(cur["file_location"] or "")
                )
            if st.form_submit_button("Update sheet music"):
                if not new_loc.strip():
                    st.warning("File location is required.")
                else:
                    rec = update_sheetmusic(
                        int(shid),
                        int(new_sid),
                        int(new_iid),
                        new_diff.strip() or None,
                        new_loc.strip(),
                    )
                    if rec:
                        st.session_state.just_updated = rec
                        st.rerun()

    st.markdown("### 🗑️ Delete")
    if sheet.empty:
        st.caption("No sheet music to delete.")
    else:
        del_shid = st.selectbox(
            "Select sheet",
            options=list(sheet_choices.keys()),
            format_func=lambda k: sheet_choices[k],
            key="sheet_del_sel",
        )
        confirm = st.checkbox("Confirm deletion", key="sheet_del_confirm")
        st.caption(
            "Deleting sheet music will also delete related UserSheetInteractions (ON DELETE CASCADE)."
        )
        if st.button("Delete selected sheet music"):
            if not confirm:
                st.warning("Please confirm before deleting.")
            else:
                rec = delete_sheetmusic(int(del_shid))
                if rec:
                    st.session_state.just_deleted = rec
                    st.rerun()


# -----------------------------
# UserSheetInteractions CRUD tab
# -----------------------------
with tab_interactions:
    st.subheader("User Sheet Interactions (favorites / ratings / access dates)")

    if st.session_state.get("just_inserted"):
        flash(
            "just_inserted",
            "✅ Inserted interaction",
            st.session_state["just_inserted"],
            ["interaction_id", "user_id", "sheet_id"],
        )
    if st.session_state.get("just_updated"):
        flash(
            "just_updated",
            "✏️ Updated interaction",
            st.session_state["just_updated"],
            ["interaction_id", "user_id", "sheet_id"],
        )
    if st.session_state.get("just_deleted"):
        flash(
            "just_deleted",
            "🗑️ Deleted interaction",
            st.session_state["just_deleted"],
            ["interaction_id", "user_id", "sheet_id"],
        )

    users = fetch_users()
    sheet_join = q_sheet_library(
        int(5000)
    )  # small schema; convenient to label sheets nicely
    interactions = fetch_interactions(int(row_limit))

    st.markdown("### Recent interactions (joined display)")
    st.dataframe(fetch_interactions_joined(int(row_limit)), use_container_width=True)

    # Build picker labels
    user_label = {
        int(r.user_id): f"{int(r.user_id)} — {r.name} ({r.email})"
        for _, r in users.iterrows()
    }

    # sheet_join columns: sheet_id, song_title, instrument_name, difficulty_level, ...
    sheet_label = {}
    if not sheet_join.empty:
        for _, r in sheet_join.iterrows():
            sid = int(r["sheet_id"])
            sheet_label[sid] = (
                f"{sid} — {r['song_title']} / {r['instrument_name']} ({r['difficulty_level'] or 'Unk'})"
            )
    else:
        # fallback if join empty
        raw_sheet = fetch_sheetmusic(5000)
        for _, r in raw_sheet.iterrows():
            sid = int(r["sheet_id"])
            sheet_label[sid] = (
                f"{sid} — song {int(r['song_id'])} / instr {int(r['instrument_id'])}"
            )

    st.markdown("### ➕ Insert")
    with st.form("usi_insert", clear_on_submit=False):
        a, b, c = st.columns(3)
        with a:
            uid = st.selectbox(
                "User*",
                options=list(user_label.keys()),
                format_func=lambda k: user_label[k],
            )
            shid = st.selectbox(
                "Sheet*",
                options=list(sheet_label.keys()),
                format_func=lambda k: sheet_label[k],
            )
        with b:
            fav = st.checkbox("Favorite", value=False)
            rating_mode = st.selectbox(
                "Rating", options=["NULL (no rating)", "1", "2", "3", "4", "5"], index=0
            )
        with c:
            dt = st.date_input("Date accessed (optional)")
            date_null = st.checkbox("Set date to NULL", value=False)

        if st.form_submit_button("Insert interaction"):
            rating_val = None if rating_mode.startswith("NULL") else int(rating_mode)
            date_val = None if date_null else dt.isoformat()
            rec = insert_interaction(
                int(uid), int(shid), date_val, bool(fav), rating_val
            )
            if rec:
                st.session_state.just_inserted = rec
                st.rerun()

    st.markdown("### ✏️ Update")
    if interactions.empty:
        st.caption("No interactions to update.")
    else:
        # Build interaction choices with compact labels
        joined = fetch_interactions_joined(int(2000))
        if not joined.empty:
            interaction_choices = {
                int(
                    r.interaction_id
                ): f"{int(r.interaction_id)} — {r.user_name}: {r.song_title} / {r.instrument_name} (fav={bool(r.favorite)}, rating={r.rating})"
                for _, r in joined.iterrows()
            }
        else:
            interaction_choices = {
                int(
                    r.interaction_id
                ): f"{int(r.interaction_id)} — user {int(r.user_id)} sheet {int(r.sheet_id)}"
                for _, r in interactions.iterrows()
            }

        iid = st.selectbox(
            "Interaction",
            options=list(interaction_choices.keys()),
            format_func=lambda k: interaction_choices[k],
            key="usi_upd_sel",
        )

        # Pull current row for defaults
        cur = fetch_df(
            """
            SELECT interaction_id, user_id, sheet_id, date_accessed, favorite, rating
            FROM usersheetinteractions
            WHERE interaction_id = :iid
            """,
            {"iid": int(iid)},
        )
        if cur.empty:
            st.error("Could not load selected interaction.")
        else:
            cur = cur.iloc[0]

            with st.form("usi_update", clear_on_submit=False):
                a, b, c = st.columns(3)
                with a:
                    new_uid = st.selectbox(
                        "User*",
                        options=list(user_label.keys()),
                        index=list(user_label.keys()).index(int(cur["user_id"])),
                        format_func=lambda k: user_label[k],
                    )
                    new_shid = st.selectbox(
                        "Sheet*",
                        options=list(sheet_label.keys()),
                        index=list(sheet_label.keys()).index(int(cur["sheet_id"])),
                        format_func=lambda k: sheet_label[k],
                    )
                with b:
                    new_fav = st.checkbox("Favorite", value=bool(cur["favorite"]))
                    # rating: allow NULL
                    r0 = cur["rating"]
                    rating_opts = ["NULL (no rating)", "1", "2", "3", "4", "5"]
                    rating_idx = 0 if pd.isna(r0) else rating_opts.index(str(int(r0)))
                    new_rating_mode = st.selectbox(
                        "Rating", options=rating_opts, index=rating_idx
                    )
                with c:
                    # date: allow NULL
                    d0 = cur["date_accessed"]
                    if pd.isna(d0):
                        d_default = None
                    else:
                        d_default = pd.to_datetime(d0).date()
                    new_dt = st.date_input(
                        "Date accessed", value=d_default if d_default else None
                    )
                    new_date_null = st.checkbox("Set date to NULL", value=pd.isna(d0))

                if st.form_submit_button("Update interaction"):
                    new_rating_val = (
                        None
                        if new_rating_mode.startswith("NULL")
                        else int(new_rating_mode)
                    )
                    new_date_val = (
                        None
                        if new_date_null
                        else (new_dt.isoformat() if new_dt else None)
                    )
                    rec = update_interaction(
                        int(iid),
                        int(new_uid),
                        int(new_shid),
                        new_date_val,
                        bool(new_fav),
                        new_rating_val,
                    )
                    if rec:
                        st.session_state.just_updated = rec
                        st.rerun()

    st.markdown("### 🗑️ Delete")
    if interactions.empty:
        st.caption("No interactions to delete.")
    else:
        del_iid = st.selectbox(
            "Select interaction",
            options=list(interaction_choices.keys()),
            format_func=lambda k: interaction_choices[k],
            key="usi_del_sel",
        )
        confirm = st.checkbox("Confirm deletion", key="usi_del_confirm")
        if st.button("Delete selected interaction"):
            if not confirm:
                st.warning("Please confirm before deleting.")
            else:
                rec = delete_interaction(int(del_iid))
                if rec:
                    st.session_state.just_deleted = rec
                    st.rerun()


# -----------------------------
# Advanced Queries tab
# -----------------------------
with tab_queries:
    st.subheader("Advanced SQL Queries")

    st.markdown("### 1) Sheet Library (JOIN across SheetMusic + Songs + Instruments)")
    df_join = q_sheet_library(int(row_limit))
    st.dataframe(df_join, use_container_width=True)
    if show_sql_help:
        st.code("JOIN query: see q_sheet_library() in app.py", language="sql")

    st.markdown("### 2) Song ratings (GROUP BY aggregation)")
    df_agg = q_song_ratings_agg(int(row_limit))
    st.dataframe(df_agg, use_container_width=True)

    st.markdown("#### Charts")
    chart_df = df_agg.copy().dropna(subset=["avg_rating"]).head(20)
    if not chart_df.empty:
        st.caption("Top 20 songs by average rating (non-null)")
        st.bar_chart(chart_df.set_index("title")["avg_rating"])
        st.caption("Favorites count (Top 20 by avg rating)")
        st.bar_chart(chart_df.set_index("title")["favorites"])
    else:
        st.info(
            "No ratings found yet (avg_rating is NULL). Add interactions in the Interactions tab to see charts."
        )

    st.markdown("### 3) Genre ranking (Window function)")
    df_win = q_genre_rank_window(int(row_limit))
    st.dataframe(df_win, use_container_width=True)
    if show_sql_help:
        st.code("Window query: see q_genre_rank_window() in app.py", language="sql")
