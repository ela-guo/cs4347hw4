DROP PROCEDURE addloans;
TRUNCATE TABLE loan;
DELIMITER $$

CREATE PROCEDURE addloans()
BEGIN
    DECLARE a INT DEFAULT 1;

    loan_loop: LOOP
        INSERT INTO loan (checkout_date, return_date, copy_no, catalog_id, card_no, emp_id ) VALUES 
        (DATE_ADD('2000-01-01 00:00:00', INTERVAL CEIL(a / 3) HOUR),
        (CASE
            WHEN CRC32(CONCAT('t', a)) % 100 < 80 THEN DATE_ADD(checkout_date, INTERVAL FLOOR(((CRC32(CONCAT('t', a)) % 34))) DAY)
            ELSE NULL
        END),
        1,
        CRC32(CONCAT('t', a)) % 30000 + 1,
        CRC32(CONCAT('a', a)) % 20000 + 1,
        CRC32(CONCAT('a', a)) % 100 + 1);

        SET a = a + 1;

        IF a = 11 THEN
            LEAVE loan_loop;
        END IF;
    END LOOP loan_loop;
END $$

DELIMITER ;

CALL addloans();
SELECT * FROM loan;