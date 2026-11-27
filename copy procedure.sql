-- DROP PROCEDURE addcopies;

DELIMITER $$

CREATE PROCEDURE addcopies()
BEGIN
    DECLARE a INT DEFAULT 1;

    copy_loop: LOOP
        INSERT INTO copy (catalog_id, status, acquired, cond, shelf_id) VALUES 
        (CRC32(CONCAT('t', a)) % 30000 + 1,
        (CASE 
		    WHEN CRC32(CONCAT('t', a)) % 100 < 70 THEN 'Available'
            WHEN CRC32(CONCAT('t', a)) % 100 < 90 THEN 'Checked Out'
            WHEN CRC32(CONCAT('t', a)) % 100 < 96 THEN 'Lost'
            ELSE 'Damaged'
	    END),
        2000 + CRC32(CONCAT('t', a)) % 26,
        (CASE 
		    WHEN CRC32(CONCAT('a', a)) % 100 < 70 THEN 'Good'
            WHEN CRC32(CONCAT('a', a)) % 100 < 90 THEN 'Worn'
            WHEN CRC32(CONCAT('t', a)) % 100 < 96 THEN 'Lost'
            ELSE 'Damaged'
	    END),
        CRC32(CONCAT('a', a)) % 500 + 1);

        SET a = a + 1;

        IF a = 100001 THEN
            LEAVE copy_loop;
        END IF;
    END LOOP copy_loop;
END $$

DELIMITER ;

CALL addcopies();
SELECT * FROM copy;