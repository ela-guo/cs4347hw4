-- part D3 addition
ALTER TABLE loan ADD COLUMN open_copy VARCHAR(40)
      GENERATED ALWAYS AS (IF(return_date IS NULL, 
                              CONCAT(catalog_id,'#', copy_no), NULL)) STORED,
      ADD UNIQUE INDEX uq_one_open_loan (open_copy);
