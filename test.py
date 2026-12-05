import math
import os
from datetime import date
from urllib.parse import urlparse

import bcrypt
import pymysql
from flask import Flask, abort, flash, redirect, render_template, request, session, url_for

from data_access import (
    LibraryActionError,
    cancel_digital_access,
    cancel_hold,
    close_db,
    checkout_copy,
    create_address,
    create_hold,
    create_patron,
    find_address_zip,
    get_active_digital_access,
    get_catalog_filter_options,
    get_genre_loans_by_membership,
    get_loan_report_years,
    get_material_detail,
    get_overdue_loans,
    get_patron_dashboard,
    get_pending_hold,
    get_patron_password,
    get_staff_password,
    get_top_borrowed_titles,
    return_loan,
    search_catalog,
    start_digital_access,
)


app = Flask(__name__)
app.secret_key = os.getenv("LIBRARY_APP_SECRET", "development-only-secret")

app.config.update(
    MYSQL_DATABASE_HOST=os.getenv("MYSQL_DATABASE_HOST", "localhost"),
    MYSQL_DATABASE_PORT=int(os.getenv("MYSQL_DATABASE_PORT", "3306")),
    MYSQL_DATABASE_USER=os.getenv("MYSQL_DATABASE_USER", "cs4347_loader_test"),
    MYSQL_DATABASE_PASSWORD=os.getenv("MYSQL_DATABASE_PASSWORD", ""),
    MYSQL_DATABASE_DB=os.getenv("MYSQL_DATABASE_DB", "library_db_test"),
)


def _safe_local_redirect(target):
    if not target:
        return None

    parsed = urlparse(target)
    if (
        parsed.scheme
        or parsed.netloc
        or not target.startswith("/")
        or target.startswith("//")
        or "\\" in target
    ):
        return None
    return target


def _patron_login_redirect_for_material():
    try:
        catalog_id = int(request.form.get("catalog_id", ""))
    except ValueError:
        return redirect(url_for("patron_login"))
    if catalog_id < 1:
        return redirect(url_for("patron_login"))

    material_url = url_for("material_detail", catalog_id=catalog_id)
    return redirect(url_for("patron_login", next=material_url))


@app.teardown_appcontext
def teardown_db(_error=None):
    close_db()


@app.route("/")
@app.route("/homepage.html")
def homepage():
    return render_template("homepage.html")


@app.route("/catalog")
def catalog_search():
    material_types = ("Book", "DVD", "CD", "E-book", "Streaming")
    sort_options = ("title", "year")
    genres, languages = get_catalog_filter_options()
    filters = {
        "keyword": request.args.get("keyword", "").strip(),
        "creator": request.args.get("creator", "").strip(),
        "genre": request.args.get("genre", "").strip(),
        "language": request.args.get("language", "").strip(),
        "year_from": None,
        "year_to": None,
        "material_type": request.args.get("material_type", "").strip(),
        "isbn": None,
        "available": request.args.get("available") == "1",
        "sort_by": request.args.get("sort_by", "title"),
    }
    if filters["genre"] not in genres:
        filters["genre"] = ""
    if filters["language"] not in languages:
        filters["language"] = ""

    for field in ("year_from", "year_to"):
        value = request.args.get(field, "").strip()
        if value:
            try:
                filters[field] = int(value)
            except ValueError:
                flash("Publication years must be whole numbers.", "error")

    isbn_text = request.args.get("isbn", "").strip()
    if isbn_text:
        if isbn_text.isdigit():
            filters["isbn"] = int(isbn_text)
        else:
            flash("ISBN must contain digits only.", "error")

    if filters["year_from"] is not None and filters["year_to"] is not None:
        if filters["year_from"] > filters["year_to"]:
            flash("The starting year must not be after the ending year.", "error")
            filters["year_from"] = None
            filters["year_to"] = None
    if filters["material_type"] not in material_types:
        filters["material_type"] = ""
    if filters["sort_by"] not in sort_options:
        filters["sort_by"] = "title"

    try:
        page = max(1, int(request.args.get("page", "1")))
    except ValueError:
        page = 1

    results, total = search_catalog(filters, page)
    total_pages = max(1, math.ceil(total / 20))
    query_args = {
        key: value
        for key, value in filters.items()
        if value not in ("", None, False)
    }
    return render_template(
        "catalog.html",
        filters=filters,
        material_types=material_types,
        genres=genres,
        languages=languages,
        results=results,
        page=page,
        total=total,
        total_pages=total_pages,
        previous_args=dict(query_args, page=page - 1),
        next_args=dict(query_args, page=page + 1),
    )


@app.route("/material/<int:catalog_id>")
def material_detail(catalog_id):
    detail = get_material_detail(catalog_id)
    if detail is None:
        abort(404)

    pending_hold = None
    active_access = None
    if session.get("role") == "patron":
        card_no = session["card_no"]
        pending_hold = get_pending_hold(card_no, catalog_id)
        if not detail["material"]["physical"]:
            active_access = get_active_digital_access(card_no, catalog_id)
    return render_template(
        "material_detail.html",
        **detail,
        pending_hold=pending_hold,
        active_access=active_access,
    )


@app.route("/patronlogin.html", methods=["GET", "POST"])
def patron_login():
    if request.method == "POST":
        next_url = _safe_local_redirect(request.form.get("next", ""))
    else:
        next_url = _safe_local_redirect(request.args.get("next", ""))

    if request.method == "POST":
        email = request.form.get("email", "").strip()
        password = request.form.get("password", "")
        try:
            patron = get_patron_password(email)
            if patron and bcrypt.checkpw(password.encode("utf-8"), bytes(patron["password"])):
                session.clear()
                session["role"] = "patron"
                session["card_no"] = patron["card_no"]
                return redirect(next_url or url_for("patron_dashboard"))
            flash("Invalid email or password.", "error")
        except pymysql.MySQLError:
            flash("The database is unavailable. Check the MySQL environment settings.", "error")
    return render_template("patronlogin.html", next_url=next_url)


@app.route("/stafflogin.html", methods=["GET", "POST"])
def staff_login():
    if request.method == "POST":
        email = request.form.get("email", "").strip()
        password = request.form.get("password", "")
        try:
            staff = get_staff_password(email)
            if staff and bcrypt.checkpw(password.encode("utf-8"), bytes(staff["password"])):
                session.clear()
                session["role"] = "staff"
                session["emp_id"] = staff["emp_id"]
                return redirect(url_for("staff_dashboard"))
            flash("Invalid email or password.", "error")
        except pymysql.MySQLError:
            flash("The database is unavailable. Check the MySQL environment settings.", "error")
    return render_template("stafflogin.html")


@app.route("/patronregistration.html", methods=["GET", "POST"])
def patron_registration():
    if request.method == "POST":
        fname = request.form.get("fname", "").strip()
        lname = request.form.get("lname", "").strip()
        email = request.form.get("email", "").strip().lower()
        phone_text = request.form.get("phone", "").strip()
        password = request.form.get("password", "")
        street = request.form.get("street", "").strip()
        city = request.form.get("city", "").strip()
        state = request.form.get("state", "").strip().upper()
        member_type = request.form.get("member_type", "").strip()

        if not all((fname, lname, email, phone_text, password, street, city, state, member_type)):
            flash("All fields are required.", "error")
        elif not phone_text.isdigit() or len(phone_text) > 15:
            flash("Phone number must contain 1 to 15 digits.", "error")
        else:
            try:
                address = find_address_zip(city, state)
                zip_code = address["zip"] if address else create_address(city, state)
                password_hash = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt())
                card_no = create_patron(
                    fname,
                    lname,
                    email,
                    password_hash,
                    street,
                    zip_code,
                    member_type,
                    phone_text,
                )
                session.clear()
                session["role"] = "patron"
                session["card_no"] = card_no
                return redirect(url_for("patron_dashboard"))
            except pymysql.err.IntegrityError as error:
                if error.args and error.args[0] == 1062:
                    flash("That email address is already registered.", "error")
                else:
                    app.logger.exception("Patron registration failed due to invalid database data.")
                    flash("Registration could not be completed. Check the information and try again.", "error")
            except pymysql.MySQLError:
                app.logger.exception("Patron registration could not connect to or update MySQL.")
                flash("The database is unavailable. Check the MySQL environment settings.", "error")

    return render_template("patronregistration.html")


@app.route("/patron/dashboard")
def patron_dashboard():
    if session.get("role") != "patron":
        return redirect(url_for("patron_login"))
    dashboard = get_patron_dashboard(session["card_no"])
    return render_template("patrondashboard.html", **dashboard)


@app.route("/staff/dashboard")
def staff_dashboard():
    if session.get("role") != "staff":
        return redirect(url_for("staff_login"))

    year_bounds = get_loan_report_years()
    current_year = date.today().year
    first_year = year_bounds["first_year"] or current_year
    last_year = year_bounds["last_year"] or current_year
    report_years = range(min(first_year, current_year), max(last_year, current_year) + 1)

    month_value = request.args.get("month", "").strip()
    try:
        selected_month = int(month_value) if month_value else date.today().month
        if selected_month < 1 or selected_month > 12:
            raise ValueError
    except ValueError:
        flash("Choose a valid report month.", "error")
        selected_month = date.today().month

    year_value = request.args.get("year", "").strip()
    try:
        selected_year = int(year_value) if year_value else current_year
        if selected_year not in report_years:
            raise ValueError
    except ValueError:
        flash("Choose a valid report year.", "error")
        selected_year = current_year

    month_start = date(selected_year, selected_month, 1)
    if month_start.month == 12:
        next_month_start = date(month_start.year + 1, 1, 1)
    else:
        next_month_start = date(month_start.year, month_start.month + 1, 1)

    genres, _languages = get_catalog_filter_options()
    selected_genre = request.args.get("genre", "").strip()
    genre_loans = None
    if selected_genre:
        if selected_genre not in genres:
            flash("Choose a valid genre.", "error")
            selected_genre = ""
        else:
            genre_loans = get_genre_loans_by_membership(selected_genre)

    return render_template(
        "staffdashboard.html",
        top_titles=get_top_borrowed_titles(month_start, next_month_start),
        selected_month=selected_month,
        selected_year=selected_year,
        report_years=report_years,
        months=tuple(enumerate(
            ("January", "February", "March", "April", "May", "June",
             "July", "August", "September", "October", "November", "December"),
            start=1,
        )),
        genres=genres,
        selected_genre=selected_genre,
        genre_loans=genre_loans,
    )


@app.route("/staff/overdue-loans")
def staff_overdue_loans():
    if session.get("role") != "staff":
        return redirect(url_for("staff_login"))

    try:
        page = int(request.args.get("page", "1"))
        if page < 1:
            raise ValueError
    except ValueError:
        flash("Page number must be a positive whole number.", "error")
        page = 1

    overdue_loans, total = get_overdue_loans(page, 20)
    total_pages = max(1, math.ceil(total / 20))
    if page > total_pages:
        return redirect(url_for("staff_overdue_loans", page=total_pages))

    return render_template(
        "overdue_loans.html",
        overdue_loans=overdue_loans,
        page=page,
        total=total,
        total_pages=total_pages,
        previous_page=page - 1,
        next_page=page + 1,
    )


@app.route("/staff/checkout", methods=["POST"])
def staff_checkout():
    if session.get("role") != "staff":
        return redirect(url_for("staff_login"))

    try:
        card_no = int(request.form.get("card_no", ""))
        catalog_id = int(request.form.get("catalog_id", ""))
        copy_no = int(request.form.get("copy_no", ""))
        if min(card_no, catalog_id, copy_no) < 1:
            raise ValueError
    except ValueError:
        flash("Enter positive numbers for patron, catalog, and copy.", "error")
        return redirect(url_for("staff_dashboard"))

    try:
        loan_id, due_date = checkout_copy(
            card_no,
            catalog_id,
            copy_no,
            session["emp_id"],
        )
        flash(
            f"Checkout complete. Loan {loan_id} is due {due_date:%Y-%m-%d}.",
            "success",
        )
    except LibraryActionError as error:
        flash(str(error), "error")
    except pymysql.MySQLError:
        app.logger.exception("Staff checkout failed in MySQL.")
        flash("Checkout could not be completed because of a database error.", "error")
    return redirect(url_for("staff_dashboard"))


@app.route("/staff/return", methods=["POST"])
def staff_return():
    if session.get("role") != "staff":
        return redirect(url_for("staff_login"))

    try:
        loan_id = int(request.form.get("loan_id", ""))
        if loan_id < 1:
            raise ValueError
    except ValueError:
        flash("Enter a positive loan ID.", "error")
        return redirect(url_for("staff_dashboard"))

    try:
        fine = return_loan(loan_id)
        flash(f"Return complete. Fine charged: ${fine:.2f}.", "success")
    except LibraryActionError as error:
        flash(str(error), "error")
    except pymysql.MySQLError:
        app.logger.exception("Staff return failed in MySQL.")
        flash("Return could not be completed because of a database error.", "error")
    return redirect(url_for("staff_dashboard"))


@app.route("/patron/holds/place", methods=["POST"])
def patron_place_hold():
    if session.get("role") != "patron":
        return _patron_login_redirect_for_material()
    try:
        catalog_id = int(request.form.get("catalog_id", ""))
        if catalog_id < 1:
            raise ValueError
    except ValueError:
        flash("Invalid catalog ID.", "error")
        return redirect(url_for("catalog_search"))

    try:
        create_hold(session["card_no"], catalog_id)
        flash("Hold placed.", "success")
    except LibraryActionError as error:
        flash(str(error), "error")
    except pymysql.MySQLError:
        app.logger.exception("Could not place patron hold.")
        flash("The hold could not be placed because of a database error.", "error")
    return redirect(url_for("material_detail", catalog_id=catalog_id))


@app.route("/patron/holds/cancel", methods=["POST"])
def patron_cancel_hold():
    if session.get("role") != "patron":
        return _patron_login_redirect_for_material()
    try:
        catalog_id = int(request.form.get("catalog_id", ""))
        if catalog_id < 1:
            raise ValueError
    except ValueError:
        flash("Invalid catalog ID.", "error")
        return redirect(url_for("catalog_search"))

    try:
        cancel_hold(session["card_no"], catalog_id)
        flash("Hold cancelled.", "success")
    except LibraryActionError as error:
        flash(str(error), "error")
    except pymysql.MySQLError:
        app.logger.exception("Could not cancel patron hold.")
        flash("The hold could not be cancelled because of a database error.", "error")
    return redirect(url_for("material_detail", catalog_id=catalog_id))


@app.route("/patron/digital-access/start", methods=["POST"])
def patron_start_digital_access():
    if session.get("role") != "patron":
        return _patron_login_redirect_for_material()
    try:
        catalog_id = int(request.form.get("catalog_id", ""))
        if catalog_id < 1:
            raise ValueError
    except ValueError:
        flash("Invalid catalog ID.", "error")
        return redirect(url_for("catalog_search"))

    try:
        end_date = start_digital_access(session["card_no"], catalog_id)
        flash(
            f"Digital access started and will end {end_date:%Y-%m-%d}.",
            "success",
        )
    except LibraryActionError as error:
        flash(str(error), "error")
    except pymysql.MySQLError:
        app.logger.exception("Could not start patron digital access.")
        flash("Digital access could not be started because of a database error.", "error")
    return redirect(url_for("material_detail", catalog_id=catalog_id))


@app.route("/patron/digital-access/cancel", methods=["POST"])
def patron_cancel_digital_access():
    if session.get("role") != "patron":
        return _patron_login_redirect_for_material()
    try:
        catalog_id = int(request.form.get("catalog_id", ""))
        if catalog_id < 1:
            raise ValueError
    except ValueError:
        flash("Invalid catalog ID.", "error")
        return redirect(url_for("catalog_search"))

    try:
        cancel_digital_access(session["card_no"], catalog_id)
        flash("Digital access cancelled.", "success")
    except LibraryActionError as error:
        flash(str(error), "error")
    except pymysql.MySQLError:
        app.logger.exception("Could not cancel patron digital access.")
        flash("Digital access could not be cancelled because of a database error.", "error")
    return redirect(url_for("material_detail", catalog_id=catalog_id))


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("homepage"))
