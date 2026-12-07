-- Preserve existing borrow records while allowing new loans without member authentication.
ALTER TABLE borrow_records
    DROP FOREIGN KEY fk_borrow_records_member,
    MODIFY COLUMN member_id INT NULL;
