--pt C3
-- INDEX 1
CREATE INDEX checkout_date ON loan (checkout_date);

-- INDEX 2
CREATE INDEX return_due_date ON loan (return_date, due_date);
