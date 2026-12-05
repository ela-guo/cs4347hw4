from datetime import date, datetime, timedelta
import os

import pymysql
from flask import g


class LibraryActionError(Exception):
    pass


def get_db():
    if "db" not in g:
        g.db = pymysql.connect(
            host=os.getenv("MYSQL_DATABASE_HOST", "localhost"),
            port=int(os.getenv("MYSQL_DATABASE_PORT", "3306")),
            user=os.getenv("MYSQL_DATABASE_USER", "cs4347_loader_test"),
            password=os.getenv("MYSQL_DATABASE_PASSWORD", ""),
            database=os.getenv("MYSQL_DATABASE_DB", "library_db_test"),
            charset="utf8mb4",
            cursorclass=pymysql.cursors.DictCursor,
            autocommit=False,
        )
    return g.db


def close_db():
    db = g.pop("db", None)
    if db is not None:
        db.close()


def get_patron_password(input_email):
    query = "SELECT card_no, password FROM patron WHERE email = %s"
    with get_db().cursor() as cursor:
        cursor.execute(query, (input_email,))
        return cursor.fetchone()


def find_address_zip(city, state):
    query = """
        SELECT zip
        FROM address
        WHERE city = %s AND state = %s
        LIMIT 1
    """
    with get_db().cursor() as cursor:
        cursor.execute(query, (city, state))
        return cursor.fetchone()


def create_address(city, state):
    query = "INSERT INTO address (city, state) VALUES (%s, %s)"
    db = get_db()
    with db.cursor() as cursor:
        cursor.execute(query, (city, state))
        return cursor.lastrowid


def create_patron(fname, lname, email, password_hash, street, zip_code, member_type, phone):
    db = get_db()
    db.autocommit(True)
    try:
        with db.cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO patron
                    (fname, lname, email, password, join_date, street, zip, member_type)
                VALUES
                    (%s, %s, %s, %s, CURDATE(), %s, %s, %s)
                """,
                (fname, lname, email, password_hash, street, zip_code, member_type),
            )
            card_no = cursor.lastrowid
            cursor.execute(
                "INSERT INTO patron_phone (card_no, phone_no) VALUES (%s, %s)",
                (card_no, phone),
            )
        return card_no
    except Exception:
        raise


def get_staff_password(input_email):
    query = "SELECT emp_id, password FROM staff WHERE email = %s"
    with get_db().cursor() as cursor:
        cursor.execute(query, (input_email,))
        return cursor.fetchone()


def get_catalog_filter_options():
    with get_db().cursor() as cursor:
        cursor.execute("SELECT DISTINCT TRIM(genre) AS value FROM material ORDER BY value")
        genres = [row["value"] for row in cursor.fetchall()]
        cursor.execute("SELECT DISTINCT TRIM(lang) AS value FROM material ORDER BY value")
        languages = [row["value"] for row in cursor.fetchall()]
    return genres, languages


def _count_active_accesses(cursor, catalog_id):
    cursor.execute(
        """
        SELECT COUNT(*) AS active_accesses
        FROM access
        WHERE catalog_id = %s
          AND start_date <= CURRENT_TIMESTAMP
          AND (end_date IS NULL OR end_date > CURRENT_TIMESTAMP)
        """,
        (catalog_id,),
    )
    return cursor.fetchone()["active_accesses"]


def get_material_detail(catalog_id):
    material_query = """
        SELECT
            m.catalog_id,
            m.title,
            m.publish_yr,
            m.lang,
            m.genre,
            m.physical,
            p.name AS publisher,
            CASE
                WHEN b.catalog_id IS NOT NULL THEN 'Book'
                WHEN d.catalog_id IS NOT NULL THEN 'DVD'
                WHEN c.catalog_id IS NOT NULL THEN 'CD'
                WHEN e.catalog_id IS NOT NULL THEN 'E-book'
                WHEN st.catalog_id IS NOT NULL THEN 'Streaming'
                ELSE 'Unknown'
            END AS material_type,
            b.isbn,
            d.runtime,
            d.rating,
            c.track_count,
            e.format AS ebook_format,
            e.licenses,
            st.conc_streams,
            st.expiration_date
        FROM material m
        JOIN publisher p ON p.pub_id = m.pub_id
        LEFT JOIN book b ON b.catalog_id = m.catalog_id
        LEFT JOIN dvd d ON d.catalog_id = m.catalog_id
        LEFT JOIN cd c ON c.catalog_id = m.catalog_id
        LEFT JOIN ebook e ON e.catalog_id = m.catalog_id
        LEFT JOIN stream_title st ON st.catalog_id = m.catalog_id
        WHERE m.catalog_id = %s
    """
    creator_query = """
        SELECT cr.name, cb.role
        FROM created_by cb
        JOIN creator cr ON cr.creator_id = cb.creator_id
        WHERE cb.catalog_id = %s
        ORDER BY cr.name, cb.role
    """
    copies_query = """
        SELECT cp.copy_no, cp.status, s.loc_desc, s.section, sf.floor
        FROM `copy` cp
        JOIN shelf s ON s.shelf_id = cp.shelf_id
        JOIN shelf_floor sf ON sf.section = s.section
        WHERE cp.catalog_id = %s
        ORDER BY cp.copy_no
    """
    with get_db().cursor() as cursor:
        cursor.execute(material_query, (catalog_id,))
        material = cursor.fetchone()
        if material is None:
            return None

        cursor.execute(creator_query, (catalog_id,))
        creators = cursor.fetchall()
        copies = []

        if material["physical"]:
            cursor.execute(copies_query, (catalog_id,))
            copies = cursor.fetchall()
        else:
            active_accesses = _count_active_accesses(cursor, catalog_id)
            if material["material_type"] == "E-book":
                material["free_licenses"] = max(0, material["licenses"] - active_accesses)
            elif material["material_type"] == "Streaming":
                if material["expiration_date"] < date.today():
                    material["free_streams"] = 0
                else:
                    material["free_streams"] = max(
                        0,
                        material["conc_streams"] - active_accesses,
                    )

    return {"material": material, "creators": creators, "copies": copies}


def get_pending_hold(card_no, catalog_id):
    query = """
        SELECT date_placed
        FROM hold
        WHERE card_no = %s AND catalog_id = %s AND status = 'Pending'
        ORDER BY date_placed DESC
        LIMIT 1
    """
    with get_db().cursor() as cursor:
        cursor.execute(query, (card_no, catalog_id))
        return cursor.fetchone()


def create_hold(card_no, catalog_id):
    db = get_db()
    db.autocommit(True)
    try:
        with db.cursor() as cursor:
            cursor.execute(
                "SELECT card_no FROM patron WHERE card_no = %s",
                (card_no,),
            )
            if cursor.fetchone() is None:
                raise LibraryActionError("Patron was not found.")

            cursor.execute(
                "SELECT catalog_id FROM material WHERE catalog_id = %s",
                (catalog_id,),
            )
            if cursor.fetchone() is None:
                raise LibraryActionError("Material was not found.")

            cursor.execute(
                """
                SELECT date_placed
                FROM hold
                WHERE card_no = %s AND catalog_id = %s AND status = 'Pending'
                LIMIT 1
                """,
                (card_no, catalog_id),
            )
            if cursor.fetchone() is not None:
                raise LibraryActionError("You already have a pending hold for this material.")

            cursor.execute(
                """
                INSERT INTO hold (card_no, catalog_id, date_placed, status)
                VALUES (%s, %s, CURRENT_TIMESTAMP, 'Pending')
                """,
                (card_no, catalog_id),
            )
    except Exception:
        raise


def cancel_hold(card_no, catalog_id):
    db = get_db()
    db.autocommit(True)
    try:
        with db.cursor() as cursor:
            cursor.execute(
                "SELECT card_no FROM patron WHERE card_no = %s",
                (card_no,),
            )
            if cursor.fetchone() is None:
                raise LibraryActionError("Patron was not found.")

            cursor.execute(
                """
                SELECT date_placed
                FROM hold
                WHERE card_no = %s AND catalog_id = %s AND status = 'Pending'
                ORDER BY date_placed DESC
                LIMIT 1
                """,
                (card_no, catalog_id),
            )
            hold = cursor.fetchone()
            if hold is None:
                raise LibraryActionError("There is no pending hold to cancel.")

            cursor.execute(
                """
                UPDATE hold
                SET status = 'Cancelled'
                WHERE card_no = %s AND catalog_id = %s AND date_placed = %s
                """,
                (card_no, catalog_id, hold["date_placed"]),
            )
    except Exception:
        raise


def get_active_digital_access(card_no, catalog_id):
    query = """
        SELECT access_type, end_date
        FROM access
        WHERE card_no = %s AND catalog_id = %s
          AND start_date <= CURRENT_TIMESTAMP
          AND (end_date IS NULL OR end_date > CURRENT_TIMESTAMP)
        ORDER BY start_date DESC
        LIMIT 1
    """
    with get_db().cursor() as cursor:
        cursor.execute(query, (card_no, catalog_id))
        return cursor.fetchone()


def cancel_digital_access(card_no, catalog_id):
    db = get_db()
    db.autocommit(True)
    try:
        with db.cursor() as cursor:
            cursor.execute(
                "SELECT card_no FROM patron WHERE card_no = %s",
                (card_no,),
            )
            if cursor.fetchone() is None:
                raise LibraryActionError("Patron was not found.")

            cursor.execute(
                """
                SELECT start_date
                FROM access
                WHERE card_no = %s AND catalog_id = %s
                  AND start_date <= CURRENT_TIMESTAMP
                  AND (end_date IS NULL OR end_date > CURRENT_TIMESTAMP)
                ORDER BY start_date DESC
                LIMIT 1
                """,
                (card_no, catalog_id),
            )
            access = cursor.fetchone()
            if access is None:
                raise LibraryActionError("You do not have active access to this material.")

            cursor.execute(
                """
                UPDATE access
                SET end_date = CURRENT_TIMESTAMP
                WHERE card_no = %s AND catalog_id = %s AND start_date = %s
                  AND (end_date IS NULL OR end_date > CURRENT_TIMESTAMP)
                """,
                (card_no, catalog_id, access["start_date"]),
            )
            if cursor.rowcount != 1:
                raise LibraryActionError("The digital access could not be cancelled.")
    except Exception:
        raise


def start_digital_access(card_no, catalog_id):
    db = get_db()
    try:
        db.begin()
        with db.cursor() as cursor:
            # Strict 2PL: serialize access decisions for this patron.
            cursor.execute(
                """
                SELECT p.card_no, m.loan_period
                FROM patron p
                JOIN membership m ON m.member_type = p.member_type
                WHERE p.card_no = %s
                FOR UPDATE
                """,
                (card_no,),
            )
            patron = cursor.fetchone()
            if patron is None:
                raise LibraryActionError("Patron was not found.")

            # Serialize capacity decisions for this material until commit.
            cursor.execute(
                """
                SELECT
                    m.physical,
                    e.licenses,
                    st.conc_streams,
                    st.expiration_date,
                    CASE
                        WHEN e.catalog_id IS NOT NULL THEN 'E-book'
                        WHEN st.catalog_id IS NOT NULL THEN 'Streaming'
                        ELSE 'Other'
                    END AS material_type
                FROM material m
                LEFT JOIN ebook e ON e.catalog_id = m.catalog_id
                LEFT JOIN stream_title st ON st.catalog_id = m.catalog_id
                WHERE m.catalog_id = %s
                FOR UPDATE
                """,
                (catalog_id,),
            )
            material = cursor.fetchone()
            if material is None:
                raise LibraryActionError("Material was not found.")
            if material["physical"]:
                raise LibraryActionError("Digital access is only available for digital materials.")
            if material["material_type"] == "Other":
                raise LibraryActionError("This material does not support digital access.")

            # Lock an existing active access row when present instead of using
            # a plain snapshot read for this duplicate-access decision.
            cursor.execute(
                """
                SELECT start_date
                FROM access
                WHERE card_no = %s AND catalog_id = %s
                  AND start_date <= CURRENT_TIMESTAMP
                  AND (end_date IS NULL OR end_date > CURRENT_TIMESTAMP)
                LIMIT 1
                FOR UPDATE
                """,
                (card_no, catalog_id),
            )
            if cursor.fetchone() is not None:
                raise LibraryActionError("You already have active access to this material.")

            if material["material_type"] == "Streaming":
                if material["expiration_date"] < date.today():
                    raise LibraryActionError("Streaming access for this material has expired.")
                capacity = material["conc_streams"]
                access_type = "Stream"
            else:
                capacity = material["licenses"]
                access_type = "Download"

            if _count_active_accesses(cursor, catalog_id) >= capacity:
                raise LibraryActionError("No digital licenses or streams are currently available.")

            cursor.execute(
                """
                INSERT INTO access (card_no, catalog_id, start_date, end_date, access_type)
                VALUES (%s, %s, CURRENT_TIMESTAMP,
                        DATE_ADD(CURRENT_TIMESTAMP, INTERVAL %s DAY), %s)
                """,
                (card_no, catalog_id, patron["loan_period"], access_type),
            )
            cursor.execute(
                """
                SELECT end_date
                FROM access
                WHERE card_no = %s AND catalog_id = %s
                  AND start_date <= CURRENT_TIMESTAMP
                  AND (end_date IS NULL OR end_date > CURRENT_TIMESTAMP)
                ORDER BY start_date DESC
                LIMIT 1
                """,
                (card_no, catalog_id),
            )
            end_date = cursor.fetchone()["end_date"]
        db.commit()
        return end_date
    except Exception:
        db.rollback()
        raise


def checkout_copy(card_no, catalog_id, copy_no, emp_id):
    db = get_db()
    try:
        db.begin()
        with db.cursor() as cursor:
            # Strict 2PL: serialize the loan-limit decision for this patron.
            cursor.execute(
                """
                SELECT p.card_no, m.max_loans, m.loan_period
                FROM patron p
                JOIN membership m ON m.member_type = p.member_type
                WHERE p.card_no = %s
                FOR UPDATE
                """,
                (card_no,),
            )
            patron = cursor.fetchone()
            if patron is None:
                raise LibraryActionError("Patron was not found.")

            # This aggregate is safe while the patron row remains locked.
            cursor.execute(
                "SELECT COUNT(*) AS open_loans FROM loan WHERE card_no = %s AND return_date IS NULL",
                (card_no,),
            )
            if cursor.fetchone()["open_loans"] >= patron["max_loans"]:
                raise LibraryActionError("This patron has reached their loan limit.")

            # Serialize availability decisions for this copy.
            cursor.execute(
                """
                SELECT status
                FROM `copy`
                WHERE catalog_id = %s AND copy_no = %s
                FOR UPDATE
                """,
                (catalog_id, copy_no),
            )
            copy = cursor.fetchone()
            if copy is None:
                raise LibraryActionError("Copy was not found.")
            if copy["status"] != "Available":
                raise LibraryActionError("That copy is not available for checkout.")

            checkout_date = datetime.now()
            due_date = checkout_date + timedelta(days=patron["loan_period"])
            cursor.execute(
                """
                INSERT INTO loan
                    (checkout_date, due_date, return_date, fines, copy_no, catalog_id, card_no, emp_id)
                VALUES (%s, %s, NULL, 0, %s, %s, %s, %s)
                """,
                (checkout_date, due_date, copy_no, catalog_id, card_no, emp_id),
            )
            loan_id = cursor.lastrowid
            cursor.execute(
                """
                UPDATE `copy`
                SET status = 'Checked Out'
                WHERE catalog_id = %s AND copy_no = %s AND status = 'Available'
                """,
                (catalog_id, copy_no),
            )
            if cursor.rowcount != 1:
                raise LibraryActionError("That copy is no longer available for checkout.")

            cursor.execute("SELECT due_date FROM loan WHERE loan_id = %s", (loan_id,))
            due_date = cursor.fetchone()["due_date"]
        db.commit()
        return loan_id, due_date
    except Exception:
        db.rollback()
        raise


def return_loan(loan_id):
    db = get_db()
    try:
        db.begin()
        with db.cursor() as cursor:
            # Serialize repeated returns of this loan.
            cursor.execute(
                """
                SELECT catalog_id, copy_no, return_date
                FROM loan
                WHERE loan_id = %s
                FOR UPDATE
                """,
                (loan_id,),
            )
            loan = cursor.fetchone()
            if loan is None:
                raise LibraryActionError("Loan was not found.")
            if loan["return_date"] is not None:
                raise LibraryActionError("This loan has already been returned.")
            if loan["catalog_id"] is None or loan["copy_no"] is None:
                raise LibraryActionError("This loan is not associated with a copy.")

            # Serialize the copy transition that completes this return.
            cursor.execute(
                """
                SELECT status
                FROM `copy`
                WHERE catalog_id = %s AND copy_no = %s
                FOR UPDATE
                """,
                (loan["catalog_id"], loan["copy_no"]),
            )
            copy = cursor.fetchone()
            if copy is None or copy["status"] != "Checked Out":
                raise LibraryActionError("The loan's copy is not marked as checked out.")

            cursor.execute(
                "UPDATE loan SET return_date = CURRENT_TIMESTAMP WHERE loan_id = %s",
                (loan_id,),
            )
            cursor.execute(
                """
                UPDATE `copy`
                SET status = 'Available'
                WHERE catalog_id = %s AND copy_no = %s AND status = 'Checked Out'
                """,
                (loan["catalog_id"], loan["copy_no"]),
            )
            if cursor.rowcount != 1:
                raise LibraryActionError("The copy could not be marked as available.")

            cursor.execute("SELECT fines FROM loan WHERE loan_id = %s", (loan_id,))
            fine = cursor.fetchone()["fines"]
        db.commit()
        return fine or 0
    except Exception:
        db.rollback()
        raise


def get_patron_dashboard(card_no):
    current_loans_query = """
        SELECT l.loan_id, l.catalog_id, m.title, l.checkout_date, l.due_date
        FROM loan l
        LEFT JOIN material m ON m.catalog_id = l.catalog_id
        WHERE l.card_no = %s AND l.return_date IS NULL
        ORDER BY l.due_date, l.loan_id
    """
    loan_history_query = """
        SELECT
            l.loan_id,
            l.catalog_id,
            m.title,
            l.checkout_date,
            l.due_date,
            l.return_date,
            COALESCE(l.fines, 0) AS fines
        FROM loan l
        LEFT JOIN material m ON m.catalog_id = l.catalog_id
        WHERE l.card_no = %s AND l.return_date IS NOT NULL
        ORDER BY l.return_date DESC, l.loan_id DESC
    """
    fines_query = """
        SELECT COALESCE(SUM(fines), 0) AS fines_owed
        FROM loan
        WHERE card_no = %s AND return_date IS NOT NULL
    """
    digital_access_query = """
        SELECT
            a.catalog_id,
            m.title,
            a.access_type,
            a.start_date,
            a.end_date,
            CASE
                WHEN a.start_date > CURRENT_TIMESTAMP THEN 'Scheduled'
                WHEN a.end_date IS NULL OR a.end_date > CURRENT_TIMESTAMP THEN 'Active'
                ELSE 'Ended'
            END AS status
        FROM access a
        LEFT JOIN material m ON m.catalog_id = a.catalog_id
        WHERE a.card_no = %s
        ORDER BY a.start_date DESC, a.catalog_id
    """
    with get_db().cursor() as cursor:
        cursor.execute(current_loans_query, (card_no,))
        current_loans = cursor.fetchall()
        cursor.execute(loan_history_query, (card_no,))
        loan_history = cursor.fetchall()
        cursor.execute(fines_query, (card_no,))
        fines_owed = cursor.fetchone()["fines_owed"]
        cursor.execute(digital_access_query, (card_no,))
        digital_access_history = cursor.fetchall()
    return {
        "current_loans": current_loans,
        "loan_history": loan_history,
        "fines_owed": fines_owed,
        "digital_access_history": digital_access_history,
    }


def get_loan_report_years():
    query = """
        SELECT MIN(YEAR(checkout_date)) AS first_year,
               MAX(YEAR(checkout_date)) AS last_year
        FROM loan
    """
    with get_db().cursor() as cursor:
        cursor.execute(query)
        return cursor.fetchone()


def get_overdue_loans(page, page_size):
    count_query = """
        SELECT COUNT(*) AS total
        FROM loan l
        JOIN patron p ON p.card_no = l.card_no
        WHERE l.return_date IS NULL
          AND l.due_date < CURRENT_TIMESTAMP
    """
    query = """
        SELECT
            l.loan_id,
            l.catalog_id,
            COALESCE(m.title, 'Material no longer in catalog') AS title,
            p.card_no,
            CONCAT(TRIM(p.fname), ' ', TRIM(p.lname)) AS patron_name,
            p.email,
            phone.phone_numbers,
            TRIM(p.street) AS street,
            TRIM(a.city) AS city,
            a.state,
            p.zip,
            l.checkout_date,
            l.due_date,
            DATEDIFF(CURRENT_DATE, DATE(l.due_date)) AS days_overdue
        FROM loan l
        JOIN patron p ON p.card_no = l.card_no
        LEFT JOIN material m ON m.catalog_id = l.catalog_id
        LEFT JOIN address a ON a.zip = p.zip
        LEFT JOIN (
            SELECT
                card_no,
                GROUP_CONCAT(phone_no ORDER BY phone_no SEPARATOR ', ') AS phone_numbers
            FROM patron_phone
            GROUP BY card_no
        ) phone ON phone.card_no = p.card_no
        WHERE l.return_date IS NULL
          AND l.due_date < CURRENT_TIMESTAMP
        ORDER BY l.due_date, p.lname, p.fname, l.loan_id
        LIMIT %s OFFSET %s
    """
    with get_db().cursor() as cursor:
        cursor.execute(count_query)
        total = cursor.fetchone()["total"]
        cursor.execute(query, (page_size, (page - 1) * page_size))
        return cursor.fetchall(), total


def get_top_borrowed_titles(month_start, next_month_start):
    query = """
        SELECT l.catalog_id, m.title, COUNT(*) AS loan_count
        FROM loan l
        JOIN material m ON m.catalog_id = l.catalog_id
        WHERE l.checkout_date >= %s
          AND l.checkout_date < %s
        GROUP BY l.catalog_id, m.title
        ORDER BY loan_count DESC, m.title, l.catalog_id
        LIMIT 10
    """
    with get_db().cursor() as cursor:
        cursor.execute(query, (month_start, next_month_start))
        return cursor.fetchall()


def get_genre_loans_by_membership(genre):
    query = """
        SELECT membership.member_type, COALESCE(genre_loans.loan_count, 0) AS loan_count
        FROM membership
        LEFT JOIN (
            SELECT p.member_type, COUNT(*) AS loan_count
            FROM loan l
            JOIN patron p ON p.card_no = l.card_no
            JOIN material m ON m.catalog_id = l.catalog_id
            WHERE TRIM(m.genre) = %s
            GROUP BY p.member_type
        ) genre_loans ON genre_loans.member_type = membership.member_type
        ORDER BY membership.member_type
    """
    with get_db().cursor() as cursor:
        cursor.execute(query, (genre,))
        return cursor.fetchall()


def search_catalog(filters, page):
    conditions = []
    parameters = []

    if filters["keyword"]:
        conditions.append("m.title LIKE %s")
        parameters.append("%" + filters["keyword"] + "%")
    if filters["creator"]:
        conditions.append(
            """
            EXISTS (
                SELECT 1
                FROM created_by cb
                JOIN creator cr ON cr.creator_id = cb.creator_id
                WHERE cb.catalog_id = m.catalog_id AND cr.name LIKE %s
            )
            """
        )
        parameters.append("%" + filters["creator"] + "%")
    if filters["genre"]:
        conditions.append("m.genre = %s")
        parameters.append(filters["genre"])
    if filters["language"]:
        conditions.append("m.lang = %s")
        parameters.append(filters["language"])
    if filters["year_from"] is not None:
        conditions.append("m.publish_yr >= %s")
        parameters.append(filters["year_from"])
    if filters["year_to"] is not None:
        conditions.append("m.publish_yr <= %s")
        parameters.append(filters["year_to"])
    if filters["material_type"]:
        subtype_conditions = {
            "Book": "EXISTS (SELECT 1 FROM book subtype "
            "WHERE subtype.catalog_id = m.catalog_id)",
            "DVD": "EXISTS (SELECT 1 FROM dvd subtype "
            "WHERE subtype.catalog_id = m.catalog_id)",
            "CD": "EXISTS (SELECT 1 FROM cd subtype "
            "WHERE subtype.catalog_id = m.catalog_id)",
            "E-book": "EXISTS (SELECT 1 FROM ebook subtype "
            "WHERE subtype.catalog_id = m.catalog_id)",
            "Streaming": "EXISTS (SELECT 1 FROM stream_title subtype "
            "WHERE subtype.catalog_id = m.catalog_id)",
        }
        conditions.append(subtype_conditions[filters["material_type"]])
    if filters["isbn"] is not None:
        conditions.append(
            "EXISTS (SELECT 1 FROM book b WHERE b.catalog_id = m.catalog_id AND b.isbn = %s)"
        )
        parameters.append(filters["isbn"])
    if filters["available"]:
        conditions.append(
            """
            (
                (
                    m.physical = TRUE
                    AND EXISTS (
                        SELECT 1 FROM `copy` cp
                        WHERE cp.catalog_id = m.catalog_id AND cp.status = 'Available'
                    )
                )
                OR
                (
                    m.physical = FALSE
                    AND (
                        EXISTS (
                            SELECT 1
                            FROM ebook e
                            WHERE e.catalog_id = m.catalog_id
                              AND e.licenses > (
                                  SELECT COUNT(*)
                                  FROM access a
                                  WHERE a.catalog_id = m.catalog_id
                                    AND a.start_date <= CURRENT_TIMESTAMP
                                    AND (a.end_date IS NULL OR a.end_date > CURRENT_TIMESTAMP)
                              )
                        )
                        OR EXISTS (
                            SELECT 1
                            FROM stream_title st
                            WHERE st.catalog_id = m.catalog_id
                              AND st.expiration_date >= CURRENT_DATE
                              AND st.conc_streams > (
                                  SELECT COUNT(*)
                                  FROM access a
                                  WHERE a.catalog_id = m.catalog_id
                                    AND a.start_date <= CURRENT_TIMESTAMP
                                    AND (a.end_date IS NULL OR a.end_date > CURRENT_TIMESTAMP)
                              )
                        )
                    )
                )
            )
            """
        )

    where_clause = " WHERE " + " AND ".join(conditions) if conditions else ""
    count_query = "SELECT COUNT(*) AS total FROM material m" + where_clause
    order_column = "m.publish_yr" if filters["sort_by"] == "year" else "m.title"
    limit = 20
    offset = (page - 1) * limit
    results_query = f"""
        SELECT
            m.catalog_id,
            m.title,
            m.publish_yr,
            m.lang,
            m.genre,
            m.physical,
            CASE
                WHEN EXISTS (SELECT 1 FROM book b WHERE b.catalog_id = m.catalog_id) THEN 'Book'
                WHEN EXISTS (SELECT 1 FROM dvd d WHERE d.catalog_id = m.catalog_id) THEN 'DVD'
                WHEN EXISTS (SELECT 1 FROM cd c WHERE c.catalog_id = m.catalog_id) THEN 'CD'
                WHEN EXISTS (SELECT 1 FROM ebook e WHERE e.catalog_id = m.catalog_id) THEN 'E-book'
                WHEN EXISTS (SELECT 1 FROM stream_title st WHERE st.catalog_id = m.catalog_id) THEN 'Streaming'
                ELSE 'Unknown'
            END AS material_type,
            (
                SELECT GROUP_CONCAT(DISTINCT cr.name ORDER BY cr.name SEPARATOR ', ')
                FROM created_by cb
                JOIN creator cr ON cr.creator_id = cb.creator_id
                WHERE cb.catalog_id = m.catalog_id
            ) AS creators
        FROM material m
        {where_clause}
        ORDER BY {order_column}, m.catalog_id
        LIMIT %s OFFSET %s
    """

    with get_db().cursor() as cursor:
        cursor.execute(count_query, parameters)
        total = cursor.fetchone()["total"]
        cursor.execute(results_query, parameters + [limit, offset])
        results = cursor.fetchall()
    return results, total
