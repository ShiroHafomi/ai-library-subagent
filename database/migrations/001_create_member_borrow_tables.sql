-- Additive schema for basic book borrowing. Existing books and user_memories are untouched.

CREATE TABLE IF NOT EXISTS borrow_records (
    id INT AUTO_INCREMENT PRIMARY KEY,
    book_id INT NOT NULL,
    borrowed_at DATETIME NOT NULL,
    due_at DATETIME NOT NULL,
    returned_at DATETIME NULL,
    status VARCHAR(32) NOT NULL DEFAULT 'borrowed',
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_borrow_book_status (book_id, status),
    CONSTRAINT fk_borrow_records_book
        FOREIGN KEY (book_id) REFERENCES books (id)
) ENGINE=InnoDB;
