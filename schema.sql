DROP DATABASE IF EXISTS library_db;
CREATE DATABASE library_db;
USE library_db;

-- Allow recursive CTEs deep enough to generate 200,000 rows
SET SESSION cte_max_recursion_depth = 1000000;

-- ================================================================ --
--                         Table creation                           --
-- ================================================================ --
CREATE TABLE membership (
    member_type     CHAR(20)        NOT NULL,
    max_loans       INT             NOT NULL, 
    loan_period     INT             NOT NULL, 
    fine_rate       DECIMAL(3,2)    NOT NULL,
    PRIMARY KEY (member_type)
) ENGINE = InnoDB;

CREATE TABLE address (
    zip             INT        AUTO_INCREMENT     NOT NULL,
    city            CHAR(30)        NOT NULL,
    state           CHAR(2)         NOT NULL,
    PRIMARY KEY (zip)
) ENGINE = InnoDB;
ALTER TABLE address AUTO_INCREMENT = 75001; 

CREATE TABLE patron (
    card_no         INT(8)  AUTO_INCREMENT         NOT NULL,
    fname           CHAR(30)    NOT NULL,
    lname           CHAR(30)    NOT NULL,
    email           VARCHAR(40)   UNIQUE  NOT NULL,
    password        VARBINARY(60)   NOT NULL,
    join_date       DATE        NOT NULL,
    street          CHAR(40)    NOT NULL,
    zip             INT         NOT NULL,
    member_type     CHAR(20)    NOT NULL,
    PRIMARY KEY (card_no),
    FOREIGN KEY (member_type) REFERENCES membership(member_type) ON DELETE RESTRICT,
    FOREIGN KEY (zip) REFERENCES address(zip) ON DELETE RESTRICT
) ENGINE = InnoDB;
-- Restricted on these deletions, since we cannot have patrons with no address or membership types. 

CREATE TABLE patron_phone (
   card_no          INT         NOT NULL,
   phone_no         INT         NOT NULL,
   FOREIGN KEY (card_no) REFERENCES patron(card_no) ON DELETE CASCADE,
   PRIMARY KEY (card_no, phone_no)    
) ENGINE = InnoDB;
-- if a patron is deleted from the system, make sure to wipe their phone number too
CREATE TABLE staff (
    emp_id          INT         NOT NULL,
    fname           CHAR(30)    NOT NULL,
    lname           CHAR(30)    NOT NULL,
    email           VARCHAR(40)    NOT NULL,
    phone_no        INT         NOT NULL,
    title           CHAR(30)    NOT NULL,
    hire_date       DATE        NOT NULL,
    PRIMARY KEY (emp_id)
) ENGINE = InnoDB;

CREATE TABLE publisher (
    pub_id          INT(8)    NOT NULL,
    name            CHAR(40)    NOT NULL,
    street          CHAR(40)    NOT NULL,
    zip             INT         NOT NULL,
    phone_no        INT         NOT NULL,
    website         VARCHAR(100),
    PRIMARY KEY (pub_id),
    FOREIGN KEY (zip) REFERENCES address (zip) ON DELETE RESTRICT
) ENGINE = InnoDB;
-- restrict deletion since we can't have publishers with no addresses
CREATE TABLE material (
    catalog_id      INT(10)         NOT NULL,
    title           CHAR(50)    NOT NULL,
    publish_yr      YEAR        NOT NULL,
    lang            CHAR(30)    NOT NULL,
    genre           CHAR(30)    NOT NULL,
    physical        BOOLEAN     NOT NULL,
    pub_id          INT(8)         NOT NULL,
    PRIMARY KEY (catalog_id),
    FOREIGN KEY (pub_id) REFERENCES publisher(pub_id) ON DELETE RESTRICT
) ENGINE = InnoDB;
-- restrict deletion because we cannot have material without publisher

CREATE TABLE book(
    catalog_id      INT(10)         NOT NULL,
    isbn            INT         NOT NULL,
    pg_count        INT         NOT NULL,
    hardcover       BOOLEAN     NOT NULL,
    PRIMARY KEY (catalog_id),
    FOREIGN KEY (catalog_id) REFERENCES material(catalog_id) ON DELETE CASCADE,
    UNIQUE(isbn)          
) ENGINE = InnoDB;
-- if the material is deleted, then the relevant sub entry should also be deleted.

CREATE TABLE dvd (
    catalog_id      INT         NOT NULL,
    runtime         INT         NOT NULL,
    rating          VARCHAR(10)     NOT NULL,
    region_code     CHAR(5)     NOT NULL, 
    PRIMARY KEY (catalog_id),
    FOREIGN KEY (catalog_id) REFERENCES material(catalog_id) ON DELETE CASCADE
) ENGINE = InnoDB;
-- same as book
CREATE TABLE cd(
    catalog_id      INT         NOT NULL,
    track_count     INT         NOT NULL,
    duration        INT         NOT NULL,
    PRIMARY KEY (catalog_id),
    FOREIGN KEY (catalog_id) REFERENCES material(catalog_id) ON DELETE CASCADE
) ENGINE = InnoDB;
-- same as book
CREATE TABLE ebook(
    catalog_id      INT         NOT NULL,
    format          CHAR(30)    NOT NULL,
    size            INT         NOT NULL,
    licenses        INT         NOT NULL,
    PRIMARY KEY (catalog_id),
    FOREIGN KEY (catalog_id) REFERENCES material(catalog_id)  ON DELETE CASCADE
) ENGINE = InnoDB;
-- same as book
CREATE TABLE stream_title(
    catalog_id      INT             NOT NULL,
    access_url      VARCHAR(100)    NOT NULL,
    expiration_date DATE            NOT NULL,
    conc_streams    INT             NOT NULL,
    PRIMARY KEY (catalog_id),
    FOREIGN KEY (catalog_id) REFERENCES material(catalog_id) ON DELETE CASCADE
) ENGINE = InnoDB;
-- same as book

CREATE TABLE loan (
    loan_id         INT(20)     AUTO_INCREMENT      NOT NULL,
    checkout_date   DATETIME    NOT NULL,
    due_date        DATETIME,
    return_date     DATETIME DEFAULT NULL,
    fines           FLOAT,
    copy_no         INT         NOT NULL,
    catalog_id      INT(8),
    card_no         INT(8),
    emp_id          INT,
    PRIMARY KEY (loan_id),
    FOREIGN KEY (catalog_id) REFERENCES material(catalog_id) ON DELETE SET NULL,
    FOREIGN KEY (card_no) REFERENCES patron(card_no) ON DELETE SET NULL,
    FOREIGN KEY (emp_id) REFERENCES staff(emp_id) ON DELETE SET NULL    
) ENGINE = InnoDB;
-- catalog id is set to null, since we want to keep record that the transaction occurred. same for removal of any others 

-- ensure return date is after checkout
DELIMITER $$
CREATE TRIGGER return_date_loan BEFORE UPDATE ON loan
    FOR EACH ROW
    BEGIN
        IF (NEW.return_date < OLD.checkout_date AND NEW.return_date IS NOT NULL) IS TRUE THEN
            SIGNAL sqlstate '45001' set message_text = 'Return date cannot be before checkout!';
        END IF;
        -- if the return date is AFTER the due date, then calculate some fines.
        IF(NEW.return_date > OLD.due_date AND NEW.return_date IS NOT NULL) IS TRUE THEN 
            -- UPDATE copy SET copy.status = 'Available' WHERE copy.catalog_id = OLD.catalog_id AND copy.copy_no = OLD.catalog_id;
            SET NEW.fines = CEIL(TIMESTAMPDIFF(DAY, OLD.due_date, NEW.return_date))*(SELECT fine_rate FROM membership JOIN patron ON patron.member_type = membership.member_type WHERE patron.card_no = 1); 
        -- ELSEIF(NEW.return_date IS NOT NULL) IS TRUE THEN 
            -- UPDATE copy SET copy.status = 'Available' WHERE copy.catalog_id = OLD.catalog_id AND copy.copy_no = OLD.catalog_id;
        END IF;
    END;

DELIMITER ;

-- for every checkout, automatically calculate the due date based on the relevant membership type's loan period
DELIMITER $$
CREATE TRIGGER due_date BEFORE INSERT ON loan
    FOR EACH ROW
    BEGIN
       -- UPDATE copy SET copy.status = 'Checked Out' WHERE copy.catalog_id = NEW.catalog_id AND copy.copy_no = NEW.catalog_id;
        IF ((SELECT member_type FROM patron WHERE patron.card_no = NEW.card_no) = 'Standard') IS TRUE THEN
            SET NEW.due_date = DATE_ADD(NEW.checkout_date, INTERVAL (SELECT loan_period FROM membership WHERE member_type = 'Standard') DAY);
        ELSEIF ((SELECT member_type FROM patron WHERE patron.card_no = NEW.card_no) = 'Student') IS TRUE THEN 
            SET NEW.due_date = DATE_ADD(NEW.checkout_date, INTERVAL (SELECT loan_period FROM membership WHERE member_type = 'Standard') DAY);
        ELSEIF ((SELECT member_type FROM patron WHERE patron.card_no = NEW.card_no) = 'Premium') IS TRUE THEN 
            SET NEW.due_date = DATE_ADD(NEW.checkout_date, INTERVAL (SELECT loan_period FROM membership WHERE member_type = 'Standard') DAY);
        END IF;
        IF (NEW.return_date > NEW.due_date) IS TRUE THEN 
            SET NEW.fines = CEIL(TIMESTAMPDIFF(DAY, NEW.due_date, NEW.return_date))*(SELECT fine_rate FROM membership JOIN patron ON patron.member_type = membership.member_type WHERE patron.card_no = 1);
        END IF;
    END;
DELIMITER ;


-- trigger that changes status of a copy to available when it's returned


CREATE TABLE shelf_floor (
    section         CHAR(50)        NOT NULL,
    floor           INT             NOT NULL,
    PRIMARY KEY (section)
) ENGINE = InnoDB;

CREATE TABLE shelf (
    shelf_id        INT(6)             NOT NULL,
    loc_desc        CHAR(100),
    section         CHAR(50)        NOT NULL,
    PRIMARY KEY (shelf_id),
    FOREIGN KEY (section) REFERENCES shelf_floor(section) ON DELETE RESTRICT
) ENGINE = InnoDB;
-- Restrict, since we shouldn't have any shelves without sections.

CREATE TABLE copy(
    catalog_id      INT(8)             NOT NULL,
    copy_no         INT    NOT NULL AUTO_INCREMENT,
    status          CHAR(20)        NOT NULL,
    acquired        YEAR            NOT NULL,
    cond            CHAR(20)        NOT NULL,
    shelf_id        INT             NOT NULL,  
    PRIMARY KEY (catalog_id, copy_no),
    FOREIGN KEY (catalog_id) REFERENCES material(catalog_id) ON DELETE RESTRICT,
    FOREIGN KEY (shelf_id) REFERENCES shelf(shelf_id) ON DELETE RESTRICT,
    CONSTRAINT check_status CHECK (status = 'Available' OR status = 'Checked Out' OR status = 'Lost' OR status = 'Damaged')
) ENGINE = InnoDB;
-- catalog id restricted, since we should delete all copies from the database first before removing the material entry 
-- shelf_id also restricted, the copy's shelf location should be adjusted before a shelf_id is deleted.

-- make sure no copies are made of digital materials
DELIMITER $$
CREATE TRIGGER of_physical AFTER INSERT ON copy 
    FOR EACH ROW
    BEGIN
        IF (SELECT physical FROM material WHERE catalog_id = NEW.catalog_id) IS FALSE THEN
            SIGNAL sqlstate '45001' set message_text = 'Cannot add copy of non-physical material!';
        END IF;
    END;

DELIMITER ;

CREATE TABLE creator (
    creator_id      INT(8)             NOT NULL,
    name            CHAR(40)        NOT NULL,
    bio             TEXT,
    PRIMARY KEY (creator_id)
) ENGINE = InnoDB;

CREATE TABLE created_by (
    creator_id      INT(8)             NOT NULL,
    catalog_id      INT(8)             NOT NULL,
    role            CHAR(30)        NOT NULL,
    PRIMARY KEY (creator_id, catalog_id),
    FOREIGN KEY (creator_id) REFERENCES creator(creator_id) ON DELETE RESTRICT,
    FOREIGN KEY (catalog_id) REFERENCES material(catalog_id) ON DELETE CASCADE
) ENGINE = InnoDB;
-- if creator deleted, must make sure we're very sure we want to remove them, since it might destroy many materials.
-- if the material has been deleted, there's no reason to preserve its record in here, so cascade is used

CREATE TABLE hold (
    card_no         INT(8)          NOT NULL,
    catalog_id      INT(8)          NOT NULL,
    date_placed     DATETIME        NOT NULL,
    status          CHAR(30)        NOT NULL,
    PRIMARY KEY (card_no, catalog_id, date_placed),
    FOREIGN KEY (card_no) REFERENCES patron(card_no) ON DELETE RESTRICT,
    FOREIGN KEY (catalog_id) REFERENCES material(catalog_id) ON DELETE RESTRICT
) ENGINE = InnoDB;
-- both card_no and catalog_id are primary key components

CREATE TABLE access (
    card_no         INT(8),
    catalog_id      INT(8),
    start_date      DATETIME        NOT NULL,
    end_date        DATETIME,
    access_type     CHAR(30)        NOT NULL,
    PRIMARY KEY (card_no, catalog_id, start_date),
    FOREIGN KEY (card_no) REFERENCES patron(card_no) ON DELETE RESTRICT,
    FOREIGN KEY (catalog_id) REFERENCES material(catalog_id) ON DELETE RESTRICT
) ENGINE = InnoDB;
-- for both, we want to keep a record of the hold having occurred, so set to null and keep the record

-- make sure we are not trying to access physical media
DELIMITER $$
CREATE TRIGGER digital_access BEFORE INSERT ON access 
    FOR EACH ROW
    BEGIN
        IF (SELECT physical FROM material WHERE catalog_id = NEW.catalog_id) IS TRUE THEN
            SIGNAL sqlstate '45001' set message_text = 'Cannot digitally access physical media!';
        END IF;
    END;

DELIMITER ;

-- make sure end of access is after start 
DELIMITER $$
CREATE TRIGGER end_date AFTER UPDATE ON access
    FOR EACH ROW
    BEGIN
        IF (end_date < start_date) IS TRUE THEN
            SIGNAL sqlstate '45001' set message_text = 'End date of access cannot be before start!';
        END IF;
    END;

DELIMITER ;

-- ================================================================ --
--                              end                                 --
-- ================================================================ --
