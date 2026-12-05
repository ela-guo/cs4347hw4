import os
import sys
import threading

import pymysql
from flask import Flask

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from data_access import checkout_copy, start_digital_access


THREAD_COUNT = 20


def checkout_worker(card_no, catalog_id, copy_no, emp_id, barrier, results, index):
    app = Flask("d4-checkout")
    try:
        with app.app_context():
            barrier.wait()
            checkout_copy(card_no, catalog_id, copy_no, emp_id)
            results[index] = "success"
    except Exception as error:
        results[index] = str(error)


def digital_worker(card_no, catalog_id, barrier, results, index):
    app = Flask("d4-digital")
    try:
        with app.app_context():
            barrier.wait()
            start_digital_access(card_no, catalog_id)
            results[index] = "success"
    except Exception as error:
        results[index] = str(error)


def run_threads(worker, arguments):
    barrier = threading.Barrier(THREAD_COUNT)
    results = [None] * THREAD_COUNT
    threads = []

    for index in range(THREAD_COUNT):
        thread = threading.Thread(
            target=worker,
            args=arguments(barrier, results, index),
        )
        threads.append(thread)
        thread.start()

    for thread in threads:
        thread.join()

    success_count = sum(result == "success" for result in results)
    print("successes:", success_count)
    print("results:", results)


def get_patrons():
    db = pymysql.connect(
        host=os.getenv("MYSQL_DATABASE_HOST", "localhost"),
        port=int(os.getenv("MYSQL_DATABASE_PORT", "3306")),
        user=os.getenv("MYSQL_DATABASE_USER", "cs4347_loader_test"),
        password=os.getenv("MYSQL_DATABASE_PASSWORD", ""),
        database=os.getenv("MYSQL_DATABASE_DB", "library_db_test"),
    )
    try:
        with db.cursor() as cursor:
            cursor.execute(
                "SELECT card_no FROM patron ORDER BY card_no LIMIT %s",
                (THREAD_COUNT,),
            )
            return [row[0] for row in cursor.fetchall()]
    finally:
        db.close()


def main():
    patrons = get_patrons()
    if len(patrons) < THREAD_COUNT:
        print("Need at least 20 patron rows.")
        return

    print("1: concurrent checkout")
    print("2: concurrent digital borrow")
    choice = input("Choice: ").strip()

    if choice == "1":
        catalog_id = int(input("Catalog ID: "))
        copy_no = int(input("Copy number: "))
        emp_id = int(input("Staff emp_id: "))
        run_threads(
            checkout_worker,
            lambda barrier, results, index: (
                patrons[index],
                catalog_id,
                copy_no,
                emp_id,
                barrier,
                results,
                index,
            ),
        )
    elif choice == "2":
        catalog_id = int(input("E-book catalog ID: "))
        run_threads(
            digital_worker,
            lambda barrier, results, index: (
                patrons[index],
                catalog_id,
                barrier,
                results,
                index,
            ),
        )
    else:
        print("Invalid choice.")


if __name__ == "__main__":
    main()
