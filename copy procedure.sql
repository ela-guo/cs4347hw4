DROP PROCEDURE IF EXISTS addcopies;

DELIMITER $$

CREATE PROCEDURE addcopies()
BEGIN
    SET SESSION cte_max_recursion_depth = 1000000;

    WITH RECURSIVE generated(n) AS (
        SELECT 1
        UNION ALL
        SELECT n + 1 FROM generated WHERE n < 100000
    ),
    copy_source AS (
        SELECT n,
               CASE
                   WHEN n <= 30000 THEN n
                   ELSE CRC32(CONCAT('t', n)) % 30000 + 1
               END AS catalog_id,
               CASE
                   WHEN CRC32(CONCAT('t', n)) % 100 < 70 THEN 'Available'
                   WHEN CRC32(CONCAT('t', n)) % 100 < 90 THEN 'Checked Out'
                   WHEN CRC32(CONCAT('t', n)) % 100 < 96 THEN 'Lost'
                   ELSE 'Damaged'
               END AS status,
               2000 + CRC32(CONCAT('t', n)) % 26 AS acquired,
               CASE
                   WHEN CRC32(CONCAT('a', n)) % 100 < 70 THEN 'Good'
                   WHEN CRC32(CONCAT('a', n)) % 100 < 95 THEN 'Worn'
                   ELSE 'Damaged'
               END AS cond,
               CRC32(CONCAT('a', n)) % 500 + 1 AS shelf_id
        FROM generated
    )
    INSERT INTO copy (catalog_id, copy_no, status, acquired, cond, shelf_id)
    SELECT catalog_id,
           ROW_NUMBER() OVER (PARTITION BY catalog_id ORDER BY n) AS copy_no,
           status,
           acquired,
           cond,
           shelf_id
    FROM copy_source;
END$$

DELIMITER ;