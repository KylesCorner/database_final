from __future__ import annotations

from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError


# -------------------------
# Helper insert functions
# -------------------------
def create_user(
    conn, name: str | None = None, email: str | None = None, password: str = "pw"
) -> int:
    name = name or f"Test User {uuid4().hex[:8]}"
    email = email or f"test_{uuid4().hex[:10]}@example.com"
    row = conn.execute(
        text(
            """
            INSERT INTO users (name, email, password)
            VALUES (:n, :e, :p)
            RETURNING user_id
            """
        ),
        {"n": name, "e": email, "p": password},
    ).fetchone()
    assert row is not None
    return int(row.user_id)


def create_instrument(
    conn,
    instrument_name: str | None = None,
    concert_key: str = "C",
    family: str = "TestFam",
) -> int:
    instrument_name = instrument_name or f"Instr {uuid4().hex[:8]}"
    row = conn.execute(
        text(
            """
            INSERT INTO instruments (instrument_name, concert_key, family)
            VALUES (:n, :k, :f)
            RETURNING instrument_id
            """
        ),
        {"n": instrument_name, "k": concert_key, "f": family},
    ).fetchone()
    assert row is not None
    return int(row.instrument_id)


def create_song(
    conn,
    title: str | None = None,
    composer: str = "Test Composer",
    genre: str = "Test",
    year: int = 2000,
) -> int:
    title = title or f"Song {uuid4().hex[:10]}"
    row = conn.execute(
        text(
            """
            INSERT INTO songs (title, composer, genre, year_composed)
            VALUES (:t, :c, :g, :y)
            RETURNING song_id
            """
        ),
        {"t": title, "c": composer, "g": genre, "y": year},
    ).fetchone()
    assert row is not None
    return int(row.song_id)


def create_sheetmusic(
    conn, song_id: int, instrument_id: int, difficulty: str = "Beginner"
) -> int:
    file_location = f"/tmp/{uuid4().hex}.pdf"
    row = conn.execute(
        text(
            """
            INSERT INTO sheetmusic (song_id, instrument_id, difficulty_level, file_location)
            VALUES (:sid, :iid, :d, :loc)
            RETURNING sheet_id
            """
        ),
        {
            "sid": int(song_id),
            "iid": int(instrument_id),
            "d": difficulty,
            "loc": file_location,
        },
    ).fetchone()
    assert row is not None
    return int(row.sheet_id)


def create_recording(conn, song_id: int, performer: str = "Test Performer") -> int:
    audio_location = f"/tmp/{uuid4().hex}.mp3"
    row = conn.execute(
        text(
            """
            INSERT INTO recordings (song_id, performer, duration, audio_location)
            VALUES (:sid, :p, :dur, :loc)
            RETURNING recording_id
            """
        ),
        {"sid": int(song_id), "p": performer, "dur": "00:01:23", "loc": audio_location},
    ).fetchone()
    assert row is not None
    return int(row.recording_id)


def create_interaction(
    conn,
    user_id: int,
    sheet_id: int,
    favorite: bool = True,
    rating: int | None = 5,
    date_accessed: str | None = "2025-01-01",
) -> int:
    row = conn.execute(
        text(
            """
            INSERT INTO usersheetinteractions (user_id, sheet_id, date_accessed, favorite, rating)
            VALUES (:uid, :shid, :dt, :fav, :r)
            RETURNING interaction_id
            """
        ),
        {
            "uid": int(user_id),
            "shid": int(sheet_id),
            "dt": date_accessed,
            "fav": bool(favorite),
            "r": rating,
        },
    ).fetchone()
    assert row is not None
    return int(row.interaction_id)


# -------------------------
# Tests: Users
# -------------------------
def test_users_crud(db_conn):
    uid = create_user(db_conn)
    row = db_conn.execute(
        text("SELECT user_id, name, email FROM users WHERE user_id = :uid"),
        {"uid": uid},
    ).fetchone()
    assert row is not None
    assert int(row.user_id) == uid

    # Update
    new_name = f"Updated {uuid4().hex[:6]}"
    db_conn.execute(
        text("UPDATE users SET name = :n WHERE user_id = :uid"),
        {"n": new_name, "uid": uid},
    )
    row2 = db_conn.execute(
        text("SELECT name FROM users WHERE user_id = :uid"), {"uid": uid}
    ).fetchone()
    assert row2 is not None
    assert row2.name == new_name

    # Delete
    db_conn.execute(text("DELETE FROM users WHERE user_id = :uid"), {"uid": uid})
    row3 = db_conn.execute(
        text("SELECT 1 FROM users WHERE user_id = :uid"), {"uid": uid}
    ).fetchone()
    assert row3 is None


def test_users_unique_email(db_conn):
    email = f"dup_{uuid4().hex[:8]}@example.com"
    _ = create_user(db_conn, email=email)

    with pytest.raises(IntegrityError):
        create_user(db_conn, email=email)


# -------------------------
# Tests: Instruments
# -------------------------
def test_instruments_crud(db_conn):
    iid = create_instrument(db_conn)
    row = db_conn.execute(
        text(
            "SELECT instrument_id, instrument_name FROM instruments WHERE instrument_id = :iid"
        ),
        {"iid": iid},
    ).fetchone()
    assert row is not None
    assert int(row.instrument_id) == iid

    new_family = "UpdatedFamily"
    db_conn.execute(
        text("UPDATE instruments SET family = :f WHERE instrument_id = :iid"),
        {"f": new_family, "iid": iid},
    )
    row2 = db_conn.execute(
        text("SELECT family FROM instruments WHERE instrument_id = :iid"), {"iid": iid}
    ).fetchone()
    assert row2 is not None
    assert row2.family == new_family

    db_conn.execute(
        text("DELETE FROM instruments WHERE instrument_id = :iid"), {"iid": iid}
    )
    row3 = db_conn.execute(
        text("SELECT 1 FROM instruments WHERE instrument_id = :iid"), {"iid": iid}
    ).fetchone()
    assert row3 is None


# -------------------------
# Tests: UserInstruments (junction)
# -------------------------
def test_userinstruments_insert_and_uniqueness(db_conn):
    uid = create_user(db_conn)
    iid = create_instrument(db_conn)

    db_conn.execute(
        text(
            "INSERT INTO userinstruments (user_id, instrument_id) VALUES (:uid, :iid)"
        ),
        {"uid": uid, "iid": iid},
    )
    row = db_conn.execute(
        text(
            "SELECT 1 FROM userinstruments WHERE user_id = :uid AND instrument_id = :iid"
        ),
        {"uid": uid, "iid": iid},
    ).fetchone()
    assert row is not None

    # Composite PK should prevent duplicates
    with pytest.raises(IntegrityError):
        db_conn.execute(
            text(
                "INSERT INTO userinstruments (user_id, instrument_id) VALUES (:uid, :iid)"
            ),
            {"uid": uid, "iid": iid},
        )


def test_userinstruments_cascade_on_user_delete(db_conn):
    uid = create_user(db_conn)
    iid = create_instrument(db_conn)
    db_conn.execute(
        text(
            "INSERT INTO userinstruments (user_id, instrument_id) VALUES (:uid, :iid)"
        ),
        {"uid": uid, "iid": iid},
    )

    # delete user -> should cascade delete link rows
    db_conn.execute(text("DELETE FROM users WHERE user_id = :uid"), {"uid": uid})
    row = db_conn.execute(
        text(
            "SELECT 1 FROM userinstruments WHERE user_id = :uid AND instrument_id = :iid"
        ),
        {"uid": uid, "iid": iid},
    ).fetchone()
    assert row is None


# -------------------------
# Tests: Songs
# -------------------------
def test_songs_crud(db_conn):
    sid = create_song(db_conn)
    row = db_conn.execute(
        text("SELECT song_id, title FROM songs WHERE song_id = :sid"), {"sid": sid}
    ).fetchone()
    assert row is not None
    assert int(row.song_id) == sid

    new_genre = "UpdatedGenre"
    db_conn.execute(
        text("UPDATE songs SET genre = :g WHERE song_id = :sid"),
        {"g": new_genre, "sid": sid},
    )
    row2 = db_conn.execute(
        text("SELECT genre FROM songs WHERE song_id = :sid"), {"sid": sid}
    ).fetchone()
    assert row2 is not None
    assert row2.genre == new_genre

    db_conn.execute(text("DELETE FROM songs WHERE song_id = :sid"), {"sid": sid})
    row3 = db_conn.execute(
        text("SELECT 1 FROM songs WHERE song_id = :sid"), {"sid": sid}
    ).fetchone()
    assert row3 is None


# -------------------------
# Tests: SheetMusic
# -------------------------
def test_sheetmusic_crud(db_conn):
    sid = create_song(db_conn)
    iid = create_instrument(db_conn)
    shid = create_sheetmusic(db_conn, song_id=sid, instrument_id=iid)

    row = db_conn.execute(
        text(
            "SELECT sheet_id, difficulty_level FROM sheetmusic WHERE sheet_id = :shid"
        ),
        {"shid": shid},
    ).fetchone()
    assert row is not None
    assert int(row.sheet_id) == shid

    db_conn.execute(
        text("UPDATE sheetmusic SET difficulty_level = :d WHERE sheet_id = :shid"),
        {"d": "Advanced", "shid": shid},
    )
    row2 = db_conn.execute(
        text("SELECT difficulty_level FROM sheetmusic WHERE sheet_id = :shid"),
        {"shid": shid},
    ).fetchone()
    assert row2 is not None
    assert row2.difficulty_level == "Advanced"

    db_conn.execute(
        text("DELETE FROM sheetmusic WHERE sheet_id = :shid"), {"shid": shid}
    )
    row3 = db_conn.execute(
        text("SELECT 1 FROM sheetmusic WHERE sheet_id = :shid"), {"shid": shid}
    ).fetchone()
    assert row3 is None


def test_sheetmusic_cascade_on_song_delete(db_conn):
    sid = create_song(db_conn)
    iid = create_instrument(db_conn)
    shid = create_sheetmusic(db_conn, song_id=sid, instrument_id=iid)

    db_conn.execute(text("DELETE FROM songs WHERE song_id = :sid"), {"sid": sid})
    row = db_conn.execute(
        text("SELECT 1 FROM sheetmusic WHERE sheet_id = :shid"), {"shid": shid}
    ).fetchone()
    assert row is None


# -------------------------
# Tests: Recordings
# -------------------------
def test_recordings_crud(db_conn):
    sid = create_song(db_conn)
    rid = create_recording(db_conn, song_id=sid)

    row = db_conn.execute(
        text(
            "SELECT recording_id, performer FROM recordings WHERE recording_id = :rid"
        ),
        {"rid": rid},
    ).fetchone()
    assert row is not None
    assert int(row.recording_id) == rid

    db_conn.execute(
        text("UPDATE recordings SET performer = :p WHERE recording_id = :rid"),
        {"p": "Updated Performer", "rid": rid},
    )
    row2 = db_conn.execute(
        text("SELECT performer FROM recordings WHERE recording_id = :rid"), {"rid": rid}
    ).fetchone()
    assert row2 is not None
    assert row2.performer == "Updated Performer"

    db_conn.execute(
        text("DELETE FROM recordings WHERE recording_id = :rid"), {"rid": rid}
    )
    row3 = db_conn.execute(
        text("SELECT 1 FROM recordings WHERE recording_id = :rid"), {"rid": rid}
    ).fetchone()
    assert row3 is None


def test_recordings_cascade_on_song_delete(db_conn):
    sid = create_song(db_conn)
    rid = create_recording(db_conn, song_id=sid)

    db_conn.execute(text("DELETE FROM songs WHERE song_id = :sid"), {"sid": sid})
    row = db_conn.execute(
        text("SELECT 1 FROM recordings WHERE recording_id = :rid"), {"rid": rid}
    ).fetchone()
    assert row is None


# -------------------------
# Tests: UserSheetInteractions
# -------------------------
def test_usersheetinteractions_crud(db_conn):
    uid = create_user(db_conn)
    sid = create_song(db_conn)
    iid = create_instrument(db_conn)
    shid = create_sheetmusic(db_conn, song_id=sid, instrument_id=iid)

    iid2 = create_interaction(
        db_conn,
        user_id=uid,
        sheet_id=shid,
        favorite=False,
        rating=4,
        date_accessed="2025-02-02",
    )

    row = db_conn.execute(
        text(
            "SELECT interaction_id, favorite, rating FROM usersheetinteractions WHERE interaction_id = :iid"
        ),
        {"iid": iid2},
    ).fetchone()
    assert row is not None
    assert int(row.interaction_id) == iid2
    assert bool(row.favorite) is False
    assert int(row.rating) == 4

    # Update
    db_conn.execute(
        text(
            """
            UPDATE usersheetinteractions
            SET favorite = TRUE, rating = 5
            WHERE interaction_id = :iid
            """
        ),
        {"iid": iid2},
    )
    row2 = db_conn.execute(
        text(
            "SELECT favorite, rating FROM usersheetinteractions WHERE interaction_id = :iid"
        ),
        {"iid": iid2},
    ).fetchone()
    assert row2 is not None
    assert bool(row2.favorite) is True
    assert int(row2.rating) == 5

    # Delete
    db_conn.execute(
        text("DELETE FROM usersheetinteractions WHERE interaction_id = :iid"),
        {"iid": iid2},
    )
    row3 = db_conn.execute(
        text("SELECT 1 FROM usersheetinteractions WHERE interaction_id = :iid"),
        {"iid": iid2},
    ).fetchone()
    assert row3 is None


def test_usersheetinteractions_rating_check_constraint(db_conn):
    uid = create_user(db_conn)
    sid = create_song(db_conn)
    iid = create_instrument(db_conn)
    shid = create_sheetmusic(db_conn, song_id=sid, instrument_id=iid)

    # rating must be BETWEEN 1 AND 5
    with pytest.raises(IntegrityError):
        create_interaction(db_conn, user_id=uid, sheet_id=shid, favorite=True, rating=6)


def test_usersheetinteractions_cascade_on_sheet_delete(db_conn):
    uid = create_user(db_conn)
    sid = create_song(db_conn)
    iid = create_instrument(db_conn)
    shid = create_sheetmusic(db_conn, song_id=sid, instrument_id=iid)
    inter_id = create_interaction(db_conn, user_id=uid, sheet_id=shid, rating=3)

    db_conn.execute(
        text("DELETE FROM sheetmusic WHERE sheet_id = :shid"), {"shid": shid}
    )
    row = db_conn.execute(
        text("SELECT 1 FROM usersheetinteractions WHERE interaction_id = :iid"),
        {"iid": inter_id},
    ).fetchone()
    assert row is None


def test_full_cascade_song_deletes_dependent_rows(db_conn):
    """
    Deleting a song should cascade to:
      - sheetmusic (ON DELETE CASCADE)
      - recordings (ON DELETE CASCADE)
      - usersheetinteractions (via sheetmusic -> interactions cascade)
    """
    uid = create_user(db_conn)
    song_id = create_song(db_conn)
    instr_id = create_instrument(db_conn)
    sheet_id = create_sheetmusic(db_conn, song_id=song_id, instrument_id=instr_id)
    rec_id = create_recording(db_conn, song_id=song_id)
    inter_id = create_interaction(db_conn, user_id=uid, sheet_id=sheet_id, rating=5)

    db_conn.execute(text("DELETE FROM songs WHERE song_id = :sid"), {"sid": song_id})

    assert (
        db_conn.execute(
            text("SELECT 1 FROM sheetmusic WHERE sheet_id = :shid"), {"shid": sheet_id}
        ).fetchone()
        is None
    )
    assert (
        db_conn.execute(
            text("SELECT 1 FROM recordings WHERE recording_id = :rid"), {"rid": rec_id}
        ).fetchone()
        is None
    )
    assert (
        db_conn.execute(
            text("SELECT 1 FROM usersheetinteractions WHERE interaction_id = :iid"),
            {"iid": inter_id},
        ).fetchone()
        is None
    )
